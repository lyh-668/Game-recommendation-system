from __future__ import annotations

import json
import os
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from config import (
    Config,
    get_config,
    load_preset,
    PRESET_CONFIGS,
)

BASE_DIR = Path(__file__).resolve().parent
SNAPSHOT_DIR = BASE_DIR / "data" / "snapshots"
DATA_FILE = BASE_DIR / "data" / "games.json"


def ensure_snapshot_dir() -> None:
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)


def load_games() -> list[dict[str, Any]]:
    with DATA_FILE.open("r", encoding="utf-8") as f:
        return json.load(f)


def rebuild_user_profile(
    feedback_history: list[dict[str, Any]],
    questionnaire_answers: dict[str, Any] | None = None,
    view_history: list[int] | None = None,
    cfg: Config | None = None,
) -> dict[str, Any]:
    config = cfg if cfg else get_config()
    
    profile = {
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
        "view_history": view_history if view_history else [],
        "created_at": datetime.now().isoformat(),
        "updated_at": datetime.now().isoformat(),
    }
    
    if questionnaire_answers:
        profile["profile_initialized"] = True
        pref = profile["preferences"]
        
        genre = questionnaire_answers.get("genre", "")
        if genre:
            pref["genres"][genre] = config.feedback.questionnaire_init
        
        platform = questionnaire_answers.get("platform", "")
        if platform:
            pref["platforms"][platform] = config.feedback.questionnaire_init
        
        difficulty = questionnaire_answers.get("difficulty", "")
        if difficulty:
            pref["difficulty"][difficulty] = config.feedback.questionnaire_init
        
        multiplayer = questionnaire_answers.get("multiplayer", "")
        if multiplayer == "yes":
            pref["multiplayer"] = True
        elif multiplayer == "no":
            pref["multiplayer"] = False
        
        duration = questionnaire_answers.get("duration", "")
        if duration:
            pref["duration"][duration] = config.feedback.questionnaire_init
        
        tags = questionnaire_answers.get("tags", [])
        for tag in tags:
            pref["tags"][tag] = config.feedback.tag_questionnaire
    
    games = load_games()
    game_map = {g["id"]: g for g in games}
    
    for fb in feedback_history:
        game_id = fb.get("game_id")
        fb_type = fb.get("type")
        
        if game_id not in game_map:
            continue
        
        game = game_map[game_id]
        pref = profile["preferences"]
        
        if fb_type == "like":
            profile["feedback"]["liked"].append(game_id)
            base_weight = 1.0
        elif fb_type == "dislike":
            profile["feedback"]["disliked"].append(game_id)
            base_weight = -1.0
        else:
            continue
        
        for genre in game["genres"]:
            current = pref["genres"].get(genre, 0.0)
            new_val = current + base_weight * config.feedback.genre
            pref["genres"][genre] = max(
                config.threshold.negative_weight_cap,
                min(config.threshold.positive_weight_cap, new_val)
            )
        
        for platform in game["platforms"]:
            current = pref["platforms"].get(platform, 0.0)
            new_val = current + base_weight * config.feedback.platform
            pref["platforms"][platform] = max(
                config.threshold.negative_weight_cap,
                min(config.threshold.positive_weight_cap, new_val)
            )
        
        for tag in game["tags"]:
            current = pref["tags"].get(tag, 0.0)
            new_val = current + base_weight * config.feedback.tag
            pref["tags"][tag] = max(
                config.threshold.negative_weight_cap,
                min(config.threshold.positive_weight_cap, new_val)
            )
        
        diff = game["difficulty"]
        current_diff = pref["difficulty"].get(diff, 0.0)
        new_diff = current_diff + base_weight * config.feedback.difficulty
        pref["difficulty"][diff] = max(
            config.threshold.negative_weight_cap,
            min(config.threshold.positive_weight_cap, new_diff)
        )
        
        dur = game["duration"]
        current_dur = pref["duration"].get(dur, 0.0)
        new_dur = current_dur + base_weight * config.feedback.duration
        pref["duration"][dur] = max(
            config.threshold.negative_weight_cap,
            min(config.threshold.positive_weight_cap, new_dur)
        )
        
        if game["multiplayer"]:
            if pref["multiplayer"] is None:
                pref["multiplayer"] = True if fb_type == "like" else False
            elif fb_type == "like":
                pref["multiplayer"] = True
    
    profile["preferences"]["genres"] = dict(profile["preferences"]["genres"])
    profile["preferences"]["platforms"] = dict(profile["preferences"]["platforms"])
    profile["preferences"]["tags"] = dict(profile["preferences"]["tags"])
    profile["preferences"]["difficulty"] = dict(profile["preferences"]["difficulty"])
    profile["preferences"]["duration"] = dict(profile["preferences"]["duration"])
    
    return profile


def save_profile_snapshot(
    profile: dict[str, Any],
    user_id: str | None = None,
    prefix: str = "snapshot",
) -> str:
    ensure_snapshot_dir()
    
    uid = user_id if user_id else f"auto_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    filename = f"{prefix}_{uid}.json"
    filepath = SNAPSHOT_DIR / filename
    
    profile["snapshot_created_at"] = datetime.now().isoformat()
    
    with filepath.open("w", encoding="utf-8") as f:
        json.dump(profile, f, ensure_ascii=False, indent=2)
    
    return str(filepath)


def load_profile_snapshot(snapshot_path: str | Path) -> dict[str, Any]:
    path = Path(snapshot_path) if isinstance(snapshot_path, str) else snapshot_path
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def list_snapshots() -> list[dict[str, Any]]:
    ensure_snapshot_dir()
    
    snapshots = []
    for filepath in SNAPSHOT_DIR.glob("*.json"):
        stat = filepath.stat()
        snapshots.append({
            "filename": filepath.name,
            "path": str(filepath),
            "created_at": datetime.fromtimestamp(stat.st_ctime).isoformat(),
            "size_bytes": stat.st_size,
        })
    
    snapshots.sort(key=lambda x: x["created_at"], reverse=True)
    return snapshots


def analyze_game_data() -> dict[str, Any]:
    games = load_games()
    
    all_genres: set[str] = set()
    all_platforms: set[str] = set()
    all_tags: set[str] = set()
    all_languages: set[str] = set()
    difficulties: set[str] = set()
    durations: set[str] = set()
    price_ranges: set[str] = set()
    
    total_price = 0
    total_rating = 0
    multiplayer_count = 0
    chinese_support_count = 0
    
    for game in games:
        all_genres.update(game["genres"])
        all_platforms.update(game["platforms"])
        all_tags.update(game["tags"])
        all_languages.update(game.get("languages", []))
        difficulties.add(game["difficulty"])
        durations.add(game["duration"])
        price_ranges.add(game.get("price_range", "unknown"))
        
        total_price += game["price"]
        total_rating += game["rating"]
        if game["multiplayer"]:
            multiplayer_count += 1
        if game.get("chinese_support", False):
            chinese_support_count += 1
    
    return {
        "total_games": len(games),
        "genres": sorted(all_genres),
        "platforms": sorted(all_platforms),
        "tags": sorted(all_tags),
        "languages": sorted(all_languages),
        "difficulties": sorted(difficulties),
        "durations": sorted(durations),
        "price_ranges": sorted(price_ranges),
        "statistics": {
            "avg_price": round(total_price / len(games), 2) if games else 0,
            "avg_rating": round(total_rating / len(games), 2) if games else 0,
            "multiplayer_ratio": round(multiplayer_count / len(games), 2) if games else 0,
            "chinese_support_ratio": round(chinese_support_count / len(games), 2) if games else 0,
        }
    }


def export_current_config() -> dict[str, Any]:
    cfg = get_config()
    return {
        "config": cfg.to_dict(),
        "available_presets": list(PRESET_CONFIGS.keys()),
        "preset_configs": PRESET_CONFIGS,
        "exported_at": datetime.now().isoformat(),
    }


def generate_demo_profile() -> dict[str, Any]:
    demo_questionnaire = {
        "genre": "动作",
        "platform": "PC",
        "difficulty": "困难",
        "multiplayer": "no",
        "duration": "中",
        "tags": ["魂系", "Roguelite", "像素风"],
    }
    
    demo_feedback = [
        {"game_id": 2, "type": "like", "timestamp": "2026-04-20T10:00:00"},
        {"game_id": 9, "type": "like", "timestamp": "2026-04-21T14:30:00"},
        {"game_id": 10, "type": "like", "timestamp": "2026-04-22T09:15:00"},
        {"game_id": 4, "type": "like", "timestamp": "2026-04-23T16:45:00"},
        {"game_id": 3, "type": "dislike", "timestamp": "2026-04-20T11:00:00"},
    ]
    
    demo_views = [2, 9, 10, 4, 18, 23, 6]
    
    profile = rebuild_user_profile(
        feedback_history=demo_feedback,
        questionnaire_answers=demo_questionnaire,
        view_history=demo_views,
    )
    
    profile["is_demo"] = True
    profile["demo_description"] = "硬核动作游戏爱好者，喜欢魂系、Roguelike类型，偏好PC平台单人游戏"
    
    return profile


def print_profile_summary(profile: dict[str, Any]) -> None:
    print("=" * 60)
    print("用户画像摘要")
    print("=" * 60)
    
    initialized = profile.get("profile_initialized", False)
    print(f"\n状态: {'已初始化 (完成问卷)' if initialized else '未初始化'}")
    
    pref = profile.get("preferences", {})
    
    print(f"\n【类型偏好】:")
    genres = pref.get("genres", {})
    if genres:
        for genre, weight in sorted(genres.items(), key=lambda x: abs(x[1]), reverse=True):
            sign = "+" if weight > 0 else ""
            print(f"  {genre}: {sign}{weight:.2f}")
    else:
        print("  无数据")
    
    print(f"\n【平台偏好】:")
    platforms = pref.get("platforms", {})
    if platforms:
        for platform, weight in sorted(platforms.items(), key=lambda x: abs(x[1]), reverse=True):
            sign = "+" if weight > 0 else ""
            print(f"  {platform}: {sign}{weight:.2f}")
    else:
        print("  无数据")
    
    print(f"\n【标签偏好 (Top 10)】:")
    tags = pref.get("tags", {})
    if tags:
        sorted_tags = sorted(tags.items(), key=lambda x: abs(x[1]), reverse=True)[:10]
        for tag, weight in sorted_tags:
            sign = "+" if weight > 0 else ""
            print(f"  {tag}: {sign}{weight:.2f}")
    else:
        print("  无数据")
    
    print(f"\n【难度偏好】:")
    difficulties = pref.get("difficulty", {})
    if difficulties:
        for diff, weight in sorted(difficulties.items(), key=lambda x: abs(x[1]), reverse=True):
            sign = "+" if weight > 0 else ""
            print(f"  {diff}: {sign}{weight:.2f}")
    else:
        print("  无数据")
    
    print(f"\n【多人模式偏好】: {pref.get('multiplayer', '未设置')}")
    
    fb = profile.get("feedback", {})
    print(f"\n【反馈记录】:")
    print(f"  喜欢: {len(fb.get('liked', []))} 个游戏")
    print(f"  不喜欢: {len(fb.get('disliked', []))} 个游戏")
    
    views = profile.get("view_history", [])
    print(f"\n【浏览历史】: {len(views)} 个游戏")
    
    print("=" * 60)


def interactive_menu() -> None:
    print("\n" + "=" * 60)
    print("游戏推荐系统 - 后台管理工具")
    print("=" * 60)
    
    while True:
        print("\n请选择操作:")
        print("  1. 分析游戏数据")
        print("  2. 生成演示用户画像")
        print("  3. 查看可用配置预设")
        print("  4. 列出快照文件")
        print("  5. 导出当前配置")
        print("  0. 退出")
        
        choice = input("\n请输入选项编号: ").strip()
        
        if choice == "1":
            print("\n正在分析游戏数据...")
            analysis = analyze_game_data()
            print(f"\n总游戏数: {analysis['total_games']}")
            print(f"类型 ({len(analysis['genres'])}): {', '.join(analysis['genres'])}")
            print(f"平台 ({len(analysis['platforms'])}): {', '.join(analysis['platforms'])}")
            print(f"标签 ({len(analysis['tags'])} 个)")
            print(f"语言 ({len(analysis['languages'])}): {', '.join(analysis['languages'])}")
            stats = analysis['statistics']
            print(f"\n统计:")
            print(f"  平均价格: ¥{stats['avg_price']}")
            print(f"  平均评分: {stats['avg_rating']}/10")
            print(f"  多人游戏占比: {stats['multiplayer_ratio']*100:.0f}%")
            print(f"  中文支持占比: {stats['chinese_support_ratio']*100:.0f}%")
        
        elif choice == "2":
            print("\n正在生成演示用户画像...")
            profile = generate_demo_profile()
            print_profile_summary(profile)
            
            save = input("\n是否保存为快照文件? (y/n): ").strip().lower()
            if save == "y":
                path = save_profile_snapshot(profile, prefix="demo")
                print(f"已保存到: {path}")
        
        elif choice == "3":
            print("\n可用配置预设:")
            for name in PRESET_CONFIGS:
                print(f"  - {name}")
                preset = load_preset(name)
                print(f"    类型权重: {preset.scoring.genre}, 平台权重: {preset.scoring.platform}")
        
        elif choice == "4":
            snapshots = list_snapshots()
            if not snapshots:
                print("\n暂无快照文件")
            else:
                print(f"\n找到 {len(snapshots)} 个快照文件:")
                for i, snap in enumerate(snapshots, 1):
                    print(f"  {i}. {snap['filename']} ({snap['size_bytes']} bytes)")
        
        elif choice == "5":
            config_data = export_current_config()
            path = SNAPSHOT_DIR / f"config_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            ensure_snapshot_dir()
            with path.open("w", encoding="utf-8") as f:
                json.dump(config_data, f, ensure_ascii=False, indent=2)
            print(f"\n配置已导出到: {path}")
        
        elif choice == "0":
            print("\n退出程序。")
            break
        
        else:
            print("\n无效选项，请重新输入。")


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1:
        cmd = sys.argv[1]
        if cmd == "demo":
            profile = generate_demo_profile()
            print_profile_summary(profile)
            if len(sys.argv) > 2 and sys.argv[2] == "--save":
                path = save_profile_snapshot(profile, prefix="demo_cli")
                print(f"\n已保存到: {path}")
        elif cmd == "analyze":
            analysis = analyze_game_data()
            print(json.dumps(analysis, ensure_ascii=False, indent=2))
        elif cmd == "config":
            config_data = export_current_config()
            print(json.dumps(config_data, ensure_ascii=False, indent=2))
        else:
            print(f"未知命令: {cmd}")
    else:
        interactive_menu()
