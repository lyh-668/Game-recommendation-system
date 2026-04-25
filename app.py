from __future__ import annotations

import json
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Any

from flask import Flask, render_template, request, redirect, url_for, session

from config import (
    Config,
    get_config,
    load_preset,
    PRESET_CONFIGS,
)

BASE_DIR = Path(__file__).resolve().parent

config = get_config()
DATA_FILE = BASE_DIR / config.data_file

app = Flask(__name__)
app.secret_key = config.app_secret_key


def load_games() -> list[dict[str, Any]]:
    with DATA_FILE.open("r", encoding="utf-8") as f:
        return json.load(f)


def get_game_by_id(game_id: int) -> dict[str, Any] | None:
    games = load_games()
    for game in games:
        if game["id"] == game_id:
            return game
    return None


def init_user_profile() -> dict[str, Any]:
    cfg = get_config()
    return {
        "profile_initialized": False,
        "preferences": {
            "genres": defaultdict(float),
            "platforms": defaultdict(float),
            "tags": defaultdict(float),
            "difficulty": defaultdict(float),
            "multiplayer": None,
            "duration": defaultdict(float),
        },
        "feedback": {
            "liked": [],
            "disliked": [],
        },
        "view_history": [],
        "created_at": None,
        "updated_at": None,
    }


def get_user_profile() -> dict[str, Any]:
    if "user_id" not in session:
        session["user_id"] = str(uuid.uuid4())
    
    if "profile" not in session:
        session["profile"] = init_user_profile()
    
    return session["profile"]


def save_user_profile(profile: dict[str, Any]) -> None:
    session["profile"] = profile


def apply_weight_cap(weight: float, cfg: Config) -> float:
    return max(
        cfg.threshold.negative_weight_cap,
        min(cfg.threshold.positive_weight_cap, weight)
    )


def update_profile_from_questionnaire(answers: dict[str, str]) -> None:
    cfg = get_config()
    profile = get_user_profile()
    pref = profile["preferences"]
    
    genre = answers.get("genre", "")
    if genre:
        pref["genres"][genre] = cfg.feedback.questionnaire_init
    
    platform = answers.get("platform", "")
    if platform:
        pref["platforms"][platform] = cfg.feedback.questionnaire_init
    
    difficulty = answers.get("difficulty", "")
    if difficulty:
        pref["difficulty"][difficulty] = cfg.feedback.questionnaire_init
    
    multiplayer = answers.get("multiplayer", "")
    if multiplayer == "yes":
        pref["multiplayer"] = True
    elif multiplayer == "no":
        pref["multiplayer"] = False
    
    duration = answers.get("duration", "")
    if duration:
        pref["duration"][duration] = cfg.feedback.questionnaire_init
    
    tag_answers = answers.getlist("tags") if hasattr(answers, "getlist") else []
    for tag in tag_answers:
        pref["tags"][tag] = cfg.feedback.tag_questionnaire
    
    profile["profile_initialized"] = True
    save_user_profile(profile)


def apply_feedback(game_id: int, feedback_type: str) -> None:
    cfg = get_config()
    profile = get_user_profile()
    game = get_game_by_id(game_id)
    
    if not game:
        return
    
    pref = profile["preferences"]
    feedback_list = profile["feedback"][feedback_type]
    
    if game_id in feedback_list:
        return
    
    feedback_list.append(game_id)
    
    base_weight = 1.0 if feedback_type == "liked" else -1.0
    
    for genre in game["genres"]:
        current = pref["genres"].get(genre, 0.0)
        new_val = current + base_weight * cfg.feedback.genre
        pref["genres"][genre] = apply_weight_cap(new_val, cfg)
    
    for platform in game["platforms"]:
        current = pref["platforms"].get(platform, 0.0)
        new_val = current + base_weight * cfg.feedback.platform
        pref["platforms"][platform] = apply_weight_cap(new_val, cfg)
    
    for tag in game["tags"]:
        current = pref["tags"].get(tag, 0.0)
        new_val = current + base_weight * cfg.feedback.tag
        pref["tags"][tag] = apply_weight_cap(new_val, cfg)
    
    diff = game["difficulty"]
    current_diff = pref["difficulty"].get(diff, 0.0)
    new_diff = current_diff + base_weight * cfg.feedback.difficulty
    pref["difficulty"][diff] = apply_weight_cap(new_diff, cfg)
    
    dur = game["duration"]
    current_dur = pref["duration"].get(dur, 0.0)
    new_dur = current_dur + base_weight * cfg.feedback.duration
    pref["duration"][dur] = apply_weight_cap(new_dur, cfg)
    
    if game["multiplayer"]:
        if pref["multiplayer"] is None:
            pref["multiplayer"] = True if feedback_type == "liked" else False
        elif feedback_type == "liked":
            pref["multiplayer"] = True
    
    save_user_profile(profile)


def record_view(game_id: int) -> None:
    cfg = get_config()
    profile = get_user_profile()
    if game_id not in profile["view_history"]:
        profile["view_history"].append(game_id)
        max_hist = cfg.decay.max_history
        if len(profile["view_history"]) > max_hist:
            profile["view_history"] = profile["view_history"][-max_hist:]
        save_user_profile(profile)


def score_game_with_profile(game: dict[str, Any], profile: dict[str, Any]) -> tuple[float, list[str]]:
    cfg = get_config()
    score = 0.0
    reasons: list[str] = []
    pref = profile["preferences"]
    
    for genre, weight in pref["genres"].items():
        if genre in game["genres"] and weight > 0:
            contrib = weight * cfg.scoring.genre
            score += contrib
            if contrib >= 2.0:
                reasons.append(f"喜欢{genre}类型")
    
    for platform, weight in pref["platforms"].items():
        if platform in game["platforms"] and weight > 0:
            contrib = weight * cfg.scoring.platform
            score += contrib
            if contrib >= 1.5:
                reasons.append(f"支持{platform}平台")
    
    for tag, weight in pref["tags"].items():
        if tag in game["tags"] and weight > 0:
            contrib = weight * cfg.scoring.tag
            score += contrib
    
    for difficulty, weight in pref["difficulty"].items():
        if difficulty == game["difficulty"] and weight > 0:
            contrib = weight * cfg.scoring.difficulty
            score += contrib
            if contrib >= 1.5:
                reasons.append(f"难度{difficulty}符合偏好")
    
    for duration, weight in pref["duration"].items():
        if duration == game["duration"] and weight > 0:
            contrib = weight * cfg.scoring.duration
            score += contrib
    
    if pref["multiplayer"] is not None:
        if pref["multiplayer"] and game["multiplayer"]:
            score += cfg.scoring.multiplayer
            reasons.append("支持多人游玩")
        elif not pref["multiplayer"] and not game["multiplayer"]:
            score += cfg.scoring.multiplayer
            reasons.append("适合单人游玩")
    
    if game["id"] in profile["feedback"]["liked"]:
        score += cfg.scoring.liked_boost
    if game["id"] in profile["feedback"]["disliked"]:
        score -= cfg.scoring.disliked_penalty
    
    score += game["rating"] * cfg.scoring.rating
    
    return round(score, 2), reasons


def recommend_based_on_profile(
    games: list[dict[str, Any]], 
    limit: int | None = None
) -> list[dict[str, Any]]:
    cfg = get_config()
    actual_limit = limit if limit is not None else cfg.recommendation.default_limit
    profile = get_user_profile()
    ranked: list[dict[str, Any]] = []
    
    for game in games:
        score, reasons = score_game_with_profile(game, profile)
        item = {**game, "score": score, "reasons": reasons}
        ranked.append(item)
    
    ranked.sort(key=lambda g: (g["score"], g["rating"]), reverse=True)
    return ranked[:actual_limit]


def calculate_similarity(game1: dict[str, Any], game2: dict[str, Any]) -> tuple[float, dict[str, float]]:
    cfg = get_config()
    sw = cfg.similarity
    
    tag_overlap = set(game1["tags"]) & set(game2["tags"])
    tag_union = set(game1["tags"]) | set(game2["tags"])
    tag_similarity = len(tag_overlap) / len(tag_union) if tag_union else 0.0
    
    platform_overlap = set(game1["platforms"]) & set(game2["platforms"])
    platform_union = set(game1["platforms"]) | set(game2["platforms"])
    platform_similarity = len(platform_overlap) / len(platform_union) if platform_union else 0.0
    
    genre_overlap = set(game1["genres"]) & set(game2["genres"])
    genre_union = set(game1["genres"]) | set(game2["genres"])
    genre_similarity = len(genre_overlap) / len(genre_union) if genre_union else 0.0
    
    difficulty_match = 1.0 if game1["difficulty"] == game2["difficulty"] else 0.0
    multiplayer_match = 1.0 if game1["multiplayer"] == game2["multiplayer"] else 0.0
    
    total_score = (
        tag_similarity * sw.tag_overlap +
        platform_similarity * sw.platform_overlap +
        genre_similarity * sw.genre_overlap +
        difficulty_match * sw.difficulty_match +
        multiplayer_match * sw.multiplayer_match
    )
    
    breakdown = {
        "tag": tag_similarity,
        "platform": platform_similarity,
        "genre": genre_similarity,
    }
    
    return total_score, breakdown


def recommend_similar_games(
    game_id: int, 
    limit: int | None = None
) -> list[dict[str, Any]]:
    cfg = get_config()
    actual_limit = limit if limit is not None else cfg.recommendation.similar_games_limit
    
    games = load_games()
    target_game = get_game_by_id(game_id)
    
    if not target_game:
        return []
    
    similar_games: list[dict[str, Any]] = []
    min_score = cfg.threshold.min_similarity_score
    
    for game in games:
        if game["id"] == game_id:
            continue
        
        similarity, breakdown = calculate_similarity(target_game, game)
        
        if similarity > min_score:
            item = {
                **game,
                "similarity": round(similarity * 100, 1),
                "similarity_breakdown": breakdown,
            }
            similar_games.append(item)
    
    similar_games.sort(key=lambda g: g["similarity"], reverse=True)
    return similar_games[:actual_limit]


def get_questionnaire_tags() -> list[str]:
    games = load_games()
    all_tags: set[str] = set()
    for game in games:
        all_tags.update(game["tags"])
    return sorted(all_tags)


def get_active_preset() -> str | None:
    return session.get("active_preset")


def set_active_preset(preset_name: str) -> None:
    if preset_name not in PRESET_CONFIGS:
        raise ValueError(f"Invalid preset: {preset_name}")
    session["active_preset"] = preset_name
    new_cfg = load_preset(preset_name)
    from config import set_config
    set_config(new_cfg)


@app.route("/")
def index() -> str:
    profile = get_user_profile()
    games = load_games()
    
    if not profile["profile_initialized"]:
        return redirect(url_for("questionnaire"))
    
    recommendations = recommend_based_on_profile(games)
    
    return render_template(
        "index.html",
        recommendations=recommendations,
        has_feedback=len(profile["feedback"]["liked"]) > 0 or len(profile["feedback"]["disliked"]) > 0,
        active_preset=get_active_preset(),
        available_presets=list(PRESET_CONFIGS.keys()),
    )


@app.route("/questionnaire", methods=["GET", "POST"])
def questionnaire() -> str:
    profile = get_user_profile()
    
    if profile["profile_initialized"]:
        return redirect(url_for("index"))
    
    if request.method == "POST":
        update_profile_from_questionnaire(request.form)
        return redirect(url_for("index"))
    
    tags = get_questionnaire_tags()
    popular_tags = tags[:12]
    
    return render_template("questionnaire.html", popular_tags=popular_tags)


@app.route("/game/<int:game_id>")
def game_detail(game_id: int) -> str:
    game = get_game_by_id(game_id)
    
    if not game:
        return redirect(url_for("index"))
    
    record_view(game_id)
    
    similar_games = recommend_similar_games(game_id)
    
    profile = get_user_profile()
    is_liked = game_id in profile["feedback"]["liked"]
    is_disliked = game_id in profile["feedback"]["disliked"]
    
    return render_template(
        "detail.html",
        game=game,
        similar_games=similar_games,
        is_liked=is_liked,
        is_disliked=is_disliked,
    )


@app.route("/feedback/<int:game_id>/<feedback_type>")
def handle_feedback(game_id: int, feedback_type: str) -> str:
    if feedback_type in ["like", "dislike"]:
        fb_type = "liked" if feedback_type == "like" else "disliked"
        apply_feedback(game_id, fb_type)
    
    redirect_url = request.args.get("redirect", url_for("index"))
    return redirect(redirect_url)


@app.route("/reset")
def reset_profile() -> str:
    session.clear()
    return redirect(url_for("questionnaire"))


@app.route("/preset/<preset_name>")
def switch_preset(preset_name: str) -> str:
    try:
        set_active_preset(preset_name)
    except ValueError:
        pass
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=True, port=5000)
