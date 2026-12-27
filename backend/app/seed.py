"""Idempotent seeding for International T20I live matches, verified Dec 2026 results, and admin user."""

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import hash_password
from app.models.ball import Ball
from app.models.match import Match
from app.models.user import User

DEMO_MATCH_ID = "demo"
ENG_AUS_MATCH_ID = "eng-aus-live"
IND_SL_2026_MATCH_ID = "ind-sl-2nd-t20i-2026"
AUS_ENG_2026_MATCH_ID = "aus-eng-5th-t20i-2026"

_LEGACY_SYNTHETIC_MATCH_IDS: tuple[str, ...] = ("ind-sl-t20i", "eng-sa-t20i")

_IND_SL_2026_SCORECARD: dict = {
    "player_of_the_match": "Ishan Kishan",
    "innings_1": {
        "team": "IND",
        "runs": 191,
        "wickets": 8,
        "overs": "20.0",
        "run_rate": 9.55,
        "extras": 8,
        "top_batters": [
            {"name": "Ishan Kishan", "runs": 82, "balls": 54, "fours": 7, "sixes": 2},
            {"name": "Tilak Varma", "runs": 30, "balls": 21, "fours": 0, "sixes": 3},
            {"name": "Vaibhav Sooryavanshi", "runs": 26, "balls": 11, "fours": 3, "sixes": 2},
            {"name": "Shivam Dube", "runs": 23, "balls": 15, "fours": 0, "sixes": 2},
            {"name": "Naman Dhir", "runs": 13, "balls": 6, "fours": 0, "sixes": 2},
        ],
        "top_bowlers": [
            {"name": "Nuwan Thushara", "overs": "4.0", "runs": 31, "wickets": 2},
            {"name": "Tharindu Ratnayake", "overs": "4.0", "runs": 37, "wickets": 2},
        ],
    },
    "innings_2": {
        "team": "SL",
        "runs": 161,
        "wickets": 7,
        "overs": "20.0",
        "run_rate": 8.05,
        "extras": 7,
        "top_batters": [
            {"name": "Tharindu Ratnayake", "runs": 50, "balls": 32, "fours": 1, "sixes": 5, "not_out": True},
            {"name": "Kamindu Mendis", "runs": 36, "balls": 32, "fours": 4, "sixes": 1},
            {"name": "Dasun Shanaka", "runs": 25},
            {"name": "Sineth Jayawardena", "runs": 19, "balls": 7},
            {"name": "Vijayakanth Viyaskanth", "runs": 12, "balls": 12},
        ],
        "top_bowlers": [
            {"name": "Arshdeep Singh", "overs": "4.0", "runs": 26, "wickets": 2},
        ],
    },
}

_AUS_ENG_2026_SCORECARD: dict = {
    "player_of_the_match": "Mitchell Marsh",
    "innings_1": {
        "team": "AUS",
        "runs": 164,
        "wickets": 10,
        "overs": "19.4",
        "run_rate": 8.34,
        "extras": 5,
        "top_batters": [
            {"name": "Mitchell Marsh", "runs": 105, "balls": 58, "fours": 7, "sixes": 9},
            {"name": "Sam Harper", "runs": 21, "balls": 20, "fours": 2, "sixes": 0},
            {"name": "Mitchell Owen", "runs": 15, "balls": 10, "fours": 3, "sixes": 0},
            {"name": "Jack Edwards", "runs": 8, "balls": 10},
        ],
        "top_bowlers": [
            {"name": "Jamie Overton", "wickets": 2},
            {"name": "Sam Curran", "wickets": 2},
            {"name": "Henry Crocombe", "wickets": 2},
        ],
    },
    "innings_2": {
        "team": "ENG",
        "runs": 131,
        "wickets": 10,
        "overs": "19.2",
        "run_rate": 6.78,
        "extras": 11,
        "top_batters": [
            {"name": "Sam Curran", "runs": 44, "balls": 29, "fours": 2, "sixes": 2},
            {"name": "Liam Dawson", "runs": 39, "balls": 30, "fours": 3, "sixes": 1},
            {"name": "James Coles", "runs": 16},
            {"name": "Adil Rashid", "runs": 7, "balls": 8},
        ],
        "top_bowlers": [
            {"name": "Joel Davies", "runs": 12, "wickets": 3},
            {"name": "Spencer Johnson", "runs": 17, "wickets": 2},
        ],
    },
}

_IND_SL_2026_SUMMARIES: dict[str, list[str]] = {
    "1": [
        "IND finished on 191/8 in 20.0 overs (run rate 9.55, extras 8).",
        "Top scorer: Ishan Kishan with 82 off 54 balls (7 fours, 2 sixes), supported by Tilak Varma (30 off 21).",
        "Best recorded bowling: Nuwan Thushara (2/31 in 4.0 ov) and Tharindu Ratnayake (2/37 in 4.0 ov).",
    ],
    "2": [
        "SL finished on 161/7 in 20.0 overs (run rate 8.05, extras 7); India won by 30 runs.",
        "Top scorer: Tharindu Ratnayake struck 50* off 32 balls (1 four, 5 sixes), with Kamindu Mendis adding 36 off 32.",
        "Best recorded bowling: Arshdeep Singh returned 2/26 in 4.0 overs.",
    ],
}

_AUS_ENG_2026_SUMMARIES: dict[str, list[str]] = {
    "1": [
        "AUS finished on 164/10 in 19.4 overs (run rate 8.34, extras 5).",
        "Top scorer: Mitchell Marsh blasted 105 off 58 balls (7 fours, 9 sixes).",
        "Recorded wicket-takers: Jamie Overton (2), Sam Curran (2), and Henry Crocombe (2).",
    ],
    "2": [
        "ENG finished on 131/10 in 19.2 overs (run rate 6.78, extras 11); Australia won by 33 runs.",
        "Top scorer: Sam Curran scored 44 off 29 balls (2 fours, 2 sixes), with Liam Dawson adding 39 off 30.",
        "Best recorded bowling: Joel Davies took 3 wickets for 12 runs and Spencer Johnson took 2 for 17.",
    ],
}

_MATCH_SEEDS: tuple[dict, ...] = (
    {
        "id": DEMO_MATCH_ID,
        "title": "India vs Australia",
        "team_a": "India",
        "team_b": "Australia",
        "team_a_code": "IND",
        "team_b_code": "AUS",
        "series_name": "International T20I Series",
        "venue": "Wankhede Stadium, Mumbai",
        "match_date": None,
        "result_summary": None,
        "final_scorecard": None,
        "overs_per_innings": 20,
        "status": "live",
        "current_innings": 1,
        "is_demo": True,
    },
    {
        "id": ENG_AUS_MATCH_ID,
        "title": "England vs Australia",
        "team_a": "England",
        "team_b": "Australia",
        "team_a_code": "ENG",
        "team_b_code": "AUS",
        "series_name": "AUS vs ENG T20I Series",
        "venue": "Melbourne Cricket Ground, Melbourne",
        "match_date": None,
        "result_summary": None,
        "final_scorecard": None,
        "overs_per_innings": 20,
        "status": "live",
        "current_innings": 1,
        "is_demo": False,
    },
    {
        "id": IND_SL_2026_MATCH_ID,
        "title": "India vs Sri Lanka",
        "team_a": "India",
        "team_b": "Sri Lanka",
        "team_a_code": "IND",
        "team_b_code": "SL",
        "series_name": "Sri Lanka tour of India 2026 · 2nd T20I",
        "venue": "Barabati Stadium, Cuttack",
        "match_date": "24 Dec 2026",
        "result_summary": "India won by 30 runs",
        "final_scorecard": _IND_SL_2026_SCORECARD,
        "innings_summaries": _IND_SL_2026_SUMMARIES,
        "overs_per_innings": 20,
        "status": "completed",
        "current_innings": 2,
        "is_demo": False,
    },
    {
        "id": AUS_ENG_2026_MATCH_ID,
        "title": "Australia vs England",
        "team_a": "Australia",
        "team_b": "England",
        "team_a_code": "AUS",
        "team_b_code": "ENG",
        "series_name": "England tour of Australia 2026 · 5th T20I",
        "venue": "Manuka Oval, Canberra",
        "match_date": "2 Dec 2026",
        "result_summary": "Australia won by 33 runs (ENG won series 3-2)",
        "final_scorecard": _AUS_ENG_2026_SCORECARD,
        "innings_summaries": _AUS_ENG_2026_SUMMARIES,
        "overs_per_innings": 20,
        "status": "completed",
        "current_innings": 2,
        "is_demo": False,
    },
)


async def seed_db(session: AsyncSession) -> None:
    """Idempotently seed 2 live simulators, 2 verified Dec 2026 results, and the admin user."""
    # Remove any legacy synthetic completed fixtures (and their synthetic balls).
    await session.execute(delete(Ball).where(Ball.match_id.in_(_LEGACY_SYNTHETIC_MATCH_IDS)))
    await session.execute(delete(Match).where(Match.id.in_(_LEGACY_SYNTHETIC_MATCH_IDS)))

    for spec in _MATCH_SEEDS:
        existing = await session.get(Match, spec["id"])
        if existing is None:
            session.add(Match(**spec))
        else:
            existing.title = spec["title"]
            existing.team_a = spec["team_a"]
            existing.team_b = spec["team_b"]
            existing.team_a_code = spec["team_a_code"]
            existing.team_b_code = spec["team_b_code"]
            existing.series_name = spec["series_name"]
            existing.venue = spec["venue"]
            existing.is_demo = spec["is_demo"]
            if spec["status"] == "completed":
                existing.status = "completed"
                existing.match_date = spec["match_date"]
                existing.result_summary = spec["result_summary"]
                existing.final_scorecard = spec["final_scorecard"]
                existing.innings_summaries = spec.get("innings_summaries")
                existing.current_innings = spec["current_innings"]

    # Ensure zero synthetic balls exist on verified completed matches.
    await session.execute(
        delete(Ball).where(
            Ball.match_id.in_((IND_SL_2026_MATCH_ID, AUS_ENG_2026_MATCH_ID))
        )
    )

    admin_email = settings.admin_email.strip().lower()
    result = await session.execute(select(User).where(User.email == admin_email))
    existing_admin = result.scalar_one_or_none()
    if existing_admin is None:
        session.add(
            User(
                email=admin_email,
                password_hash=hash_password(settings.admin_password),
                name=settings.admin_name.strip() or "Krikbuzz Admin",
                role="admin",
            )
        )

    await session.commit()
