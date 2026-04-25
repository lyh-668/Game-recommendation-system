from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ScoringWeights:
    genre: float = 3.0
    platform: float = 2.0
    tag: float = 1.5
    difficulty: float = 2.0
    duration: float = 1.0
    multiplayer: float = 2.0
    rating: float = 0.3
    liked_boost: float = 10.0
    disliked_penalty: float = 100.0


@dataclass
class FeedbackWeights:
    genre: float = 0.8
    platform: float = 0.5
    tag: float = 1.0
    difficulty: float = 0.6
    duration: float = 0.4
    questionnaire_init: float = 2.0
    tag_questionnaire: float = 1.5


@dataclass
class SimilarityWeights:
    tag_overlap: float = 0.4
    platform_overlap: float = 0.2
    genre_overlap: float = 0.25
    difficulty_match: float = 0.1
    multiplayer_match: float = 0.05


@dataclass
class DecayConfig:
    enabled: bool = False
    view_decay_rate: float = 0.95
    feedback_half_life_days: int = 30
    max_history: int = 20


@dataclass
class ThresholdConfig:
    min_similarity_score: float = 0.05
    min_recommendation_score: float = 0.0
    negative_weight_cap: float = -5.0
    positive_weight_cap: float = 10.0


@dataclass
class RecommendationConfig:
    default_limit: int = 5
    similar_games_limit: int = 4
    randomize_enabled: bool = False
    diversity_factor: float = 0.0


@dataclass
class Config:
    scoring: ScoringWeights = field(default_factory=ScoringWeights)
    feedback: FeedbackWeights = field(default_factory=FeedbackWeights)
    similarity: SimilarityWeights = field(default_factory=SimilarityWeights)
    decay: DecayConfig = field(default_factory=DecayConfig)
    threshold: ThresholdConfig = field(default_factory=ThresholdConfig)
    recommendation: RecommendationConfig = field(default_factory=RecommendationConfig)
    
    app_secret_key: str = "game_recommendation_secret_key_2024"
    data_file: str = "data/games.json"
    profile_snapshot_dir: str = "data/snapshots"
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "scoring": self.scoring.__dict__,
            "feedback": self.feedback.__dict__,
            "similarity": self.similarity.__dict__,
            "decay": self.decay.__dict__,
            "threshold": self.threshold.__dict__,
            "recommendation": self.recommendation.__dict__,
        }
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Config":
        config = cls()
        if "scoring" in data:
            config.scoring = ScoringWeights(**data["scoring"])
        if "feedback" in data:
            config.feedback = FeedbackWeights(**data["feedback"])
        if "similarity" in data:
            config.similarity = SimilarityWeights(**data["similarity"])
        if "decay" in data:
            config.decay = DecayConfig(**data["decay"])
        if "threshold" in data:
            config.threshold = ThresholdConfig(**data["threshold"])
        if "recommendation" in data:
            config.recommendation = RecommendationConfig(**data["recommendation"])
        return config


_default_config: Config | None = None


def get_config() -> Config:
    global _default_config
    if _default_config is None:
        _default_config = Config()
    return _default_config


def set_config(config: Config) -> None:
    global _default_config
    _default_config = config


PRESET_CONFIGS = {
    "conservative": {
        "scoring": {
            "genre": 4.0,
            "platform": 1.0,
            "tag": 1.0,
        },
        "feedback": {
            "genre": 1.2,
            "tag": 0.5,
        },
        "threshold": {
            "min_similarity_score": 0.15,
        },
    },
    "exploration": {
        "scoring": {
            "genre": 1.5,
            "platform": 1.5,
            "tag": 2.5,
            "rating": 0.8,
        },
        "feedback": {
            "tag": 1.5,
        },
        "recommendation": {
            "diversity_factor": 0.3,
        },
    },
    "platform_first": {
        "scoring": {
            "genre": 2.0,
            "platform": 4.0,
        },
        "similarity": {
            "platform_overlap": 0.4,
            "tag_overlap": 0.2,
        },
    },
}


def load_preset(preset_name: str) -> Config:
    if preset_name not in PRESET_CONFIGS:
        raise ValueError(f"Unknown preset: {preset_name}. Available: {list(PRESET_CONFIGS.keys())}")
    
    base = Config()
    preset_data = PRESET_CONFIGS[preset_name]
    
    if "scoring" in preset_data:
        for key, value in preset_data["scoring"].items():
            if hasattr(base.scoring, key):
                setattr(base.scoring, key, value)
    
    if "feedback" in preset_data:
        for key, value in preset_data["feedback"].items():
            if hasattr(base.feedback, key):
                setattr(base.feedback, key, value)
    
    if "similarity" in preset_data:
        for key, value in preset_data["similarity"].items():
            if hasattr(base.similarity, key):
                setattr(base.similarity, key, value)
    
    if "threshold" in preset_data:
        for key, value in preset_data["threshold"].items():
            if hasattr(base.threshold, key):
                setattr(base.threshold, key, value)
    
    if "recommendation" in preset_data:
        for key, value in preset_data["recommendation"].items():
            if hasattr(base.recommendation, key):
                setattr(base.recommendation, key, value)
    
    return base
