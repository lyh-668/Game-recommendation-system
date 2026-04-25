from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from flask import Flask, render_template, request

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "data" / "games.json"

app = Flask(__name__)


def load_games() -> list[dict[str, Any]]:
    with DATA_FILE.open("r", encoding="utf-8") as f:
        return json.load(f)


def score_game(game: dict[str, Any], form: dict[str, str]) -> tuple[int, list[str]]:
    score = 0
    reasons: list[str] = []

    preferred_genre = form.get("genre", "").strip()
    preferred_platform = form.get("platform", "").strip()
    preferred_difficulty = form.get("difficulty", "").strip()
    preferred_multiplayer = form.get("multiplayer", "").strip()
    preferred_duration = form.get("duration", "").strip()

    if preferred_genre and preferred_genre in game["genres"]:
        score += 3
        reasons.append(f"类型匹配：{preferred_genre}")

    if preferred_platform and preferred_platform in game["platforms"]:
        score += 2
        reasons.append(f"平台支持：{preferred_platform}")

    if preferred_difficulty and preferred_difficulty == game["difficulty"]:
        score += 2
        reasons.append(f"难度符合：{preferred_difficulty}")

    if preferred_multiplayer == "yes" and game["multiplayer"]:
        score += 2
        reasons.append("支持多人")
    elif preferred_multiplayer == "no" and not game["multiplayer"]:
        score += 2
        reasons.append("适合单人")

    if preferred_duration and preferred_duration == game["duration"]:
        score += 1
        reasons.append(f"时长偏好匹配：{preferred_duration}")

    return score, reasons


def recommend_games(games: list[dict[str, Any]], form: dict[str, str]) -> list[dict[str, Any]]:
    ranked: list[dict[str, Any]] = []
    for game in games:
        score, reasons = score_game(game, form)
        item = {**game, "score": score, "reasons": reasons}
        ranked.append(item)

    ranked.sort(key=lambda g: (g["score"], g["rating"]), reverse=True)
    return ranked[:5]


@app.route("/", methods=["GET", "POST"])
def index() -> str:
    games = load_games()
    recommendations: list[dict[str, Any]] = []

    if request.method == "POST":
        recommendations = recommend_games(games, request.form.to_dict())

    return render_template("index.html", recommendations=recommendations)


if __name__ == "__main__":
    app.run(debug=True)
