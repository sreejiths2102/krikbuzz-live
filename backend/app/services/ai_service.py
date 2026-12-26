"""LLM integration for grounded commentary, chat moderation, and match Q&A."""

import json
import logging
import os
import re
import time
from collections.abc import Iterable, Mapping
from typing import Any

import httpx

from app.core.config import settings
from app.services.cricket_engine import compute_scorecard

logger = logging.getLogger(__name__)

_WIDE_TYPES = frozenset({"wide"})
_NOBALL_TYPES = frozenset({"noball", "no_ball", "no-ball"})

_REFUSAL_MESSAGE = "I don't have enough data from this match to answer that."
_UNAVAILABLE_MESSAGE = (
    "The AI assistant is temporarily unavailable or rate-limited. "
    "Please try again in a moment."
)

_PLACEHOLDER_KEYS = frozenset({"", "your-llm-api-key-here", "changeme", "none"})

# Backoff timer for background commentary after a 429 so Ask/Moderation keep quota.
_COMMENTARY_COOLDOWN_SECONDS = 60.0
_commentary_backoff_until: float = 0.0

# Fast deterministic baseline filter for unambiguous abuse, profanity, slurs, and threats.
# Avoids common cricket terminology (e.g. "smash", "destroy", "attack", "kill the chase").
_ABUSE_PATTERN = re.compile(
    r"\b("
    r"fuck(?:ing|er|ers|ed|s)?|"
    r"shit(?:ty|head|s)?|"
    r"bitch(?:es|ing)?|"
    r"asshole(?:s)?|"
    r"bastard(?:s)?|"
    r"dickhead(?:s)?|"
    r"cunt(?:s)?|"
    r"slut(?:s)?|"
    r"whore(?:s)?|"
    r"retard(?:ed|s)?|"
    r"nigg(?:er|a)(?:s)?|"
    r"fag(?:got)?(?:s)?|"
    r"chutiya(?:s)?|"
    r"madarchod|"
    r"bhenchod|"
    r"behenchod|"
    r"gaandu|"
    r"harami|"
    r"idiot(?:s)?|"
    r"moron(?:s)?|"
    r"loser(?:s)?\s+die|"
    r"kys|"
    r"kill\s+yourself|"
    r"go\s+die"
    r")\b",
    re.IGNORECASE,
)

_DEFAULT_MODELS: dict[str, str] = {
    "gemini": "gemini-3.5-flash-lite",
    "groq": "llama-3.1-8b-instant",
    "openrouter": "google/gemini-3.5-flash-lite",
    "openai": "gpt-4o-mini",
}

_OPENAI_COMPAT_BASE_URLS: dict[str, str] = {
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "openai": "https://api.openai.com/v1",
}


def _get_field(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, Mapping):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _normalize_extra_type(value: Any) -> str | None:
    if value is None:
        return None
    cleaned = str(value).strip().lower().replace("-", "_").replace(" ", "_")
    if cleaned == "no_ball":
        return "noball"
    return cleaned or None


def _is_legal_ball(ball: Any) -> bool:
    extra_type = _normalize_extra_type(_get_field(ball, "extra_type"))
    if extra_type in (_WIDE_TYPES | _NOBALL_TYPES):
        return False
    return bool(_get_field(ball, "is_legal", True))


def _format_overs(legal_balls: int) -> str:
    return f"{legal_balls // 6}.{legal_balls % 6}"


def _strip_code_fences(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped, flags=re.IGNORECASE)
        stripped = re.sub(r"\s*```$", "", stripped)
    return stripped.strip()


def _get_llm_config() -> dict[str, str] | None:
    """Resolve provider, model, base URL, and API key from env / settings."""
    api_key = (os.getenv("LLM_API_KEY") or settings.llm_api_key or "").strip()
    if api_key.lower() in _PLACEHOLDER_KEYS:
        return None

    provider = (os.getenv("LLM_PROVIDER") or settings.llm_provider or "").strip().lower()
    if not provider:
        if api_key.startswith(("AIza", "AQ.")):
            provider = "gemini"
        elif api_key.startswith("gsk_"):
            provider = "groq"
        elif api_key.startswith("sk-or-"):
            provider = "openrouter"
        elif os.getenv("LLM_BASE_URL") or settings.llm_base_url:
            provider = "openai"
        else:
            provider = "gemini"

    model = (
        os.getenv("LLM_MODEL") or settings.llm_model or ""
    ).strip() or _DEFAULT_MODELS.get(provider, _DEFAULT_MODELS["openai"])
    base_url = (
        os.getenv("LLM_BASE_URL")
        or settings.llm_base_url
        or _OPENAI_COMPAT_BASE_URLS.get(provider, _OPENAI_COMPAT_BASE_URLS["openai"])
    ).rstrip("/")

    return {
        "api_key": api_key,
        "provider": provider,
        "model": model,
        "base_url": base_url,
    }


async def _call_llm(
    *,
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.0,
    max_tokens: int = 256,
    json_mode: bool = False,
    timeout: float = 10.0,
) -> str | None:
    """Call Gemini or an OpenAI-compatible chat endpoint via async httpx."""
    cfg = _get_llm_config()
    if cfg is None:
        return None

    provider = cfg["provider"]
    model = cfg["model"]
    api_key = cfg["api_key"]

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            if provider == "gemini":
                url = (
                    f"https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{model}:generateContent"
                )
                gen_config: dict[str, Any] = {
                    "temperature": temperature,
                    "maxOutputTokens": max_tokens,
                }
                if json_mode:
                    gen_config["responseMimeType"] = "application/json"
                payload: dict[str, Any] = {
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                    "generationConfig": gen_config,
                }
                response = await client.post(
                    url,
                    headers={"x-goog-api-key": api_key},
                    json=payload,
                )
                response.raise_for_status()
                data = response.json()
                candidates = data.get("candidates") or []
                if not candidates:
                    return None
                parts = (candidates[0].get("content") or {}).get("parts") or []
                text = "".join(str(p.get("text", "")) for p in parts).strip()
                return text or None

            url = f"{cfg['base_url']}/chat/completions"
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            }
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            if json_mode:
                payload["response_format"] = {"type": "json_object"}
            response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
            choices = data.get("choices") or []
            if not choices:
                return None
            content = (choices[0].get("message") or {}).get("content", "")
            text = str(content).strip()
            return text or None
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429:
            global _commentary_backoff_until
            _commentary_backoff_until = time.monotonic() + _COMMENTARY_COOLDOWN_SECONDS
        logger.warning(
            "LLM HTTP error (provider=%s, model=%s, status=%s): %s",
            provider,
            model,
            exc.response.status_code,
            exc.response.text[:300],
        )
        return None
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
        logger.warning("LLM request failed (provider=%s, model=%s): %s", provider, model, exc)
        return None


def build_match_stats_snapshot(match: Any, balls: Iterable[Any]) -> dict[str, Any]:
    """Build a deterministic, strictly grounded match statistics snapshot."""
    ordered_balls = sorted(
        list(balls),
        key=lambda b: int(_get_field(b, "seq", 0) or 0),
    )
    scorecard = compute_scorecard(ordered_balls)
    current_innings = int(scorecard["current_innings"])

    innings_totals: dict[str, dict[str, Any]] = {}
    for inn in (1, 2):
        inn_balls = [b for b in ordered_balls if int(_get_field(b, "innings", 1) or 1) == inn]
        if inn_balls:
            inn_sc = compute_scorecard(inn_balls)
            innings_totals[str(inn)] = {
                "runs": inn_sc["runs"],
                "wickets": inn_sc["wickets"],
                "overs": inn_sc["overs"],
                "run_rate": inn_sc["run_rate"],
            }

    active_balls = [
        b
        for b in ordered_balls
        if int(_get_field(b, "innings", 1) or 1) == current_innings
    ]

    # Top batters sorted by runs DESC, balls_faced ASC, name ASC.
    top_batters: list[dict[str, Any]] = []
    for name, stats in scorecard["batters"].items():
        balls_faced = int(stats["balls_faced"])
        runs = int(stats["runs"])
        strike_rate = round((runs * 100) / balls_faced, 2) if balls_faced > 0 else 0.0
        top_batters.append(
            {
                "name": name,
                "runs": runs,
                "balls_faced": balls_faced,
                "fours": int(stats["fours"]),
                "sixes": int(stats["sixes"]),
                "out": bool(stats["out"]),
                "strike_rate": strike_rate,
            }
        )
    top_batters.sort(key=lambda b: (-b["runs"], b["balls_faced"], b["name"]))

    # Top bowlers sorted by wickets DESC, economy ASC, legal_balls DESC, name ASC.
    top_bowlers: list[dict[str, Any]] = []
    for name, stats in scorecard["bowlers"].items():
        legal_balls = int(stats["legal_balls"])
        runs_conceded = int(stats["runs_conceded"])
        economy = round((runs_conceded * 6) / legal_balls, 2) if legal_balls > 0 else 0.0
        top_bowlers.append(
            {
                "name": name,
                "wickets": int(stats["wickets"]),
                "runs_conceded": runs_conceded,
                "legal_balls": legal_balls,
                "overs": stats["overs"],
                "economy": economy,
            }
        )
    top_bowlers.sort(key=lambda bw: (-bw["wickets"], bw["economy"], -bw["legal_balls"], bw["name"]))

    # Over-by-over runs and fall of wickets for the active innings.
    overs_map: dict[int, dict[str, int]] = {}
    fall_of_wickets: list[dict[str, Any]] = []
    running_runs = 0
    running_wickets = 0
    running_legal_balls = 0

    for ball in active_balls:
        over_num = int(_get_field(ball, "over", 1) or 1)
        runs_bat = int(_get_field(ball, "runs_bat", 0) or 0)
        extras = int(_get_field(ball, "extras", 0) or 0)
        is_legal = _is_legal_ball(ball)
        is_wicket = bool(_get_field(ball, "is_wicket", False))

        total_ball_runs = runs_bat + extras
        running_runs += total_ball_runs
        if is_legal:
            running_legal_balls += 1

        entry = overs_map.setdefault(
            over_num,
            {"over": over_num, "runs": 0, "wickets": 0, "legal_balls": 0},
        )
        entry["runs"] += total_ball_runs
        if is_legal:
            entry["legal_balls"] += 1

        if is_wicket:
            running_wickets += 1
            entry["wickets"] += 1
            fall_of_wickets.append(
                {
                    "wicket": running_wickets,
                    "score": f"{running_runs}/{running_wickets}",
                    "overs": _format_overs(running_legal_balls),
                    "batter": str(_get_field(ball, "batter", "")),
                    "bowler": str(_get_field(ball, "bowler", "")),
                    "wicket_kind": _get_field(ball, "wicket_kind"),
                    "over": over_num,
                    "ball_in_over": int(_get_field(ball, "ball_in_over", 0) or 0),
                    "seq": int(_get_field(ball, "seq", 0) or 0),
                }
            )

    over_by_over_runs = [overs_map[k] for k in sorted(overs_map)]

    last_6_deliveries = [
        {
            "seq": int(_get_field(ball, "seq", 0) or 0),
            "innings": int(_get_field(ball, "innings", 1) or 1),
            "over": int(_get_field(ball, "over", 1) or 1),
            "ball_in_over": int(_get_field(ball, "ball_in_over", 0) or 0),
            "batter": str(_get_field(ball, "batter", "")),
            "bowler": str(_get_field(ball, "bowler", "")),
            "runs_bat": int(_get_field(ball, "runs_bat", 0) or 0),
            "extras": int(_get_field(ball, "extras", 0) or 0),
            "extra_type": _normalize_extra_type(_get_field(ball, "extra_type")),
            "is_legal": _is_legal_ball(ball),
            "is_wicket": bool(_get_field(ball, "is_wicket", False)),
            "wicket_kind": _get_field(ball, "wicket_kind"),
            "commentary": _get_field(ball, "commentary"),
        }
        for ball in ordered_balls[-6:]
    ]

    match_info: dict[str, Any] = {}
    if match is not None:
        match_info = {
            "id": _get_field(match, "id"),
            "title": _get_field(match, "title"),
            "team_a": _get_field(match, "team_a"),
            "team_b": _get_field(match, "team_b"),
            "overs_per_innings": _get_field(match, "overs_per_innings"),
            "status": _get_field(match, "status"),
            "current_innings": current_innings,
        }

    return {
        "match": match_info,
        "team_score": f"{scorecard['runs']}/{scorecard['wickets']}",
        "runs": scorecard["runs"],
        "wickets": scorecard["wickets"],
        "legal_balls": scorecard["legal_balls"],
        "overs": scorecard["overs"],
        "run_rate": scorecard["run_rate"],
        "current_innings": current_innings,
        "current_over": scorecard["current_over"],
        "innings_totals": innings_totals,
        "top_batters": top_batters,
        "top_bowlers": top_bowlers,
        "over_by_over_runs": over_by_over_runs,
        "fall_of_wickets": fall_of_wickets,
        "last_6_deliveries": last_6_deliveries,
    }


async def moderate_chat(text: str) -> tuple[bool, str]:
    """Moderate a fan chat message via fast local filter then LLM JSON classification."""
    cleaned = (text or "").strip()
    if not cleaned:
        return False, "Message cannot be empty"

    if _ABUSE_PATTERN.search(cleaned):
        return False, "Message contains abusive or inappropriate language"

    system_prompt = (
        "You are a strict live cricket fan-chat moderator. "
        "Normal cricket banter and excitement are allowed; hate speech, slurs, harassment, "
        "threats, profanity, spam, or personal abuse are disallowed. "
        'Respond ONLY with strict JSON: {"allowed": true|false, "reason": "short explanation"}.'
    )
    user_prompt = json.dumps({"message": cleaned})

    raw = await _call_llm(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=0.0,
        max_tokens=100,
        json_mode=True,
        timeout=6.0,
    )
    if raw is None:
        return True, "Allowed"

    try:
        parsed = json.loads(_strip_code_fences(raw))
        allowed = parsed.get("allowed")
        reason = str(parsed.get("reason") or ("Allowed" if allowed else "Flagged by moderation"))
        if isinstance(allowed, bool):
            return allowed, reason
    except (json.JSONDecodeError, AttributeError, TypeError):
        logger.warning("Failed to parse LLM moderation JSON: %r", raw)

    return True, "Allowed"


def _fallback_commentary(single_ball: Mapping[str, Any]) -> str:
    over = max(0, int(single_ball.get("over") or 1) - 1)
    ball = single_ball.get("ball", 1)
    batter = single_ball.get("batter") or "The batter"
    bowler = single_ball.get("bowler") or "the bowler"
    runs = int(single_ball.get("runs") or 0)
    extra_type = single_ball.get("extra_type")
    is_wicket = bool(single_ball.get("is_wicket", False))
    wicket_type = single_ball.get("wicket_type") or "out"
    label = f"{over}.{ball}"

    if is_wicket:
        return f"WICKET on {label}! {bowler} dismisses {batter} ({wicket_type.replace('_', ' ')})."
    if extra_type == "wide":
        return f"{label}: Wide ball from {bowler}, gifting an extra run."
    if extra_type == "noball":
        if runs >= 4:
            return f"{label}: No-ball from {bowler} and {batter} still crunches it for {runs}!"
        if runs > 0:
            return f"{label}: No-ball from {bowler}, with {batter} picking up {runs} off the bat."
        return f"{label}: No-ball from {bowler}, free extra for the batting side."
    if runs == 6:
        return f"SIX on {label}! {batter} launches {bowler} high over the boundary."
    if runs == 4:
        return f"FOUR on {label}! {batter} finds the fence off {bowler}."
    if runs == 0:
        return f"{label}: Dot ball — {bowler} keeps {batter} quiet."
    if runs == 1:
        return f"{label}: {batter} works {bowler} away for a single."
    return f"{label}: {batter} picks up {runs} runs off {bowler}."


async def generate_ball_commentary(ball_data: dict[str, Any]) -> str:
    """Generate one grounded commentary sentence strictly from a single delivery's data."""
    single_ball: dict[str, Any] = {
        "over": ball_data.get("over"),
        "ball": ball_data.get("ball_in_over", ball_data.get("ball")),
        "batter": ball_data.get("batter"),
        "bowler": ball_data.get("bowler"),
        "runs": int(ball_data.get("runs_bat", ball_data.get("runs", 0)) or 0),
        "extra_type": _normalize_extra_type(ball_data.get("extra_type")),
        "is_wicket": bool(ball_data.get("is_wicket", False)),
        "wicket_type": ball_data.get("wicket_kind", ball_data.get("wicket_type")),
    }

    if time.monotonic() < _commentary_backoff_until:
        return _fallback_commentary(single_ball)

    system_prompt = (
        "You are a live cricket commentator. Given JSON for ONE delivery only, "
        "write EXACTLY ONE vivid, natural sentence describing that delivery. "
        "Use only the facts in the JSON. Never invent total scores, strike rates, "
        "partnerships, crowd details, or previous deliveries."
    )
    user_prompt = json.dumps(single_ball)

    raw = await _call_llm(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=0.4,
        max_tokens=80,
        json_mode=False,
        timeout=6.0,
    )
    if not raw:
        return _fallback_commentary(single_ball)

    cleaned = " ".join(raw.replace("\n", " ").split()).strip().strip('"').strip("'")
    if not cleaned:
        return _fallback_commentary(single_ball)

    # Ensure strictly one sentence.
    first_sentence = re.split(r"(?<=[.!?])\s+", cleaned, maxsplit=1)[0].strip()
    return first_sentence or _fallback_commentary(single_ball)


async def answer_match_question(question: str, stats_snapshot: dict[str, Any]) -> str:
    """Answer a fan's question strictly from the provided match stats snapshot JSON."""
    cleaned_question = (question or "").strip()
    if not cleaned_question:
        return "Please ask a question about the match."

    system_prompt = (
        "You are a factual cricket match assistant. Answer the user's question STRICTLY "
        "using only the numbers and facts present in the provided match stats JSON.\n"
        "- Never guess, extrapolate, or invent any statistic, player, weather, pitch condition, "
        "venue, or historical record.\n"
        "- If the JSON does not contain enough information to answer the question accurately, "
        f'refuse clearly by saying: "{_REFUSAL_MESSAGE}"'
    )
    user_prompt = json.dumps(
        {
            "stats_snapshot": stats_snapshot,
            "question": cleaned_question,
        }
    )

    raw = await _call_llm(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=0.0,
        max_tokens=200,
        json_mode=False,
        timeout=10.0,
    )
    if not raw:
        return _UNAVAILABLE_MESSAGE
    return raw.strip()
