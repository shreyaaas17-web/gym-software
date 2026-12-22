from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


FitnessGoal = Literal["strength", "hypertrophy", "fat_loss", "endurance", "general"]
ExperienceLevel = Literal["beginner", "intermediate", "advanced"]
InjuryArea = Literal["knee", "shoulder", "lower_back", "wrist", "elbow"]
AssistantType = Literal[
    "general",
    "diet",
    "fitness",
    "enquiries",
    "lobby",
    "kitchen",
    "squat_rack",
    "reception",
]
CoachMode = Literal["lobby", "kitchen", "squat_rack", "reception"]


class FitnessProfileIn(BaseModel):
    goal: FitnessGoal = "general"
    experience_level: ExperienceLevel = "beginner"
    days_per_week: int = Field(default=3, ge=2, le=6)
    session_minutes: int = Field(default=60, ge=20, le=120)
    location: Literal["gym", "home"] = "gym"
    equipment: list[str] = Field(default_factory=list, max_length=40)
    injuries: list[InjuryArea] = Field(default_factory=list, max_length=5)
    dietary_preferences: list[str] = Field(default_factory=list, max_length=12)
    allergies: list[str] = Field(default_factory=list, max_length=12)
    ai_data_sharing_consent: bool = False

    @field_validator("equipment", "dietary_preferences", "allergies", mode="before")
    @classmethod
    def clean_string_lists(cls, value):
        if value is None:
            return []
        if not isinstance(value, list):
            raise ValueError("must be a list of strings")
        if any(not isinstance(item, str) for item in value):
            raise ValueError("must contain only strings")

        cleaned = []
        for item in value:
            item = item.strip()
            if not item:
                continue
            if len(item) > 80:
                raise ValueError("each entry must be 80 characters or fewer")
            if item not in cleaned:
                cleaned.append(item)
        return cleaned


class ConversationCreate(BaseModel):
    title: str = Field(default="New conversation", min_length=1, max_length=120)
    assistant: AssistantType = "general"

    @field_validator("title")
    @classmethod
    def trim_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("title cannot be blank")
        return value


class ChatMessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=4000)

    @field_validator("content")
    @classmethod
    def non_blank_content(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("message cannot be blank")
        return value


class UnifiedChatIn(BaseModel):
    mode: CoachMode = "lobby"
    content: str = Field(min_length=1, max_length=4000)
    conversation_id: Optional[str] = None
    gym_id: Optional[str] = None

    @field_validator("content")
    @classmethod
    def non_blank_unified_content(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("message cannot be blank")
        return value


class WorkoutGenerationIn(BaseModel):
    goal: Optional[FitnessGoal] = None
    experience_level: Optional[ExperienceLevel] = None
    days_per_week: Optional[int] = Field(default=None, ge=2, le=6)
    session_minutes: Optional[int] = Field(default=None, ge=20, le=120)
    location: Optional[Literal["gym", "home"]] = None
    equipment: Optional[list[str]] = Field(default=None, max_length=40)
    injuries: Optional[list[InjuryArea]] = Field(default=None, max_length=5)


class DietPlanRequest(BaseModel):
    additional_preferences: str = Field(default="", max_length=500)

    @field_validator("additional_preferences")
    @classmethod
    def trim_preferences(cls, value: str) -> str:
        return value.strip()


class MealSuggestion(BaseModel):
    meal: Literal["breakfast", "lunch", "snack", "dinner"]
    options: list[str] = Field(min_length=1, max_length=4)


class DietPlanContent(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    summary: str = Field(min_length=1, max_length=500)
    meals: list[MealSuggestion] = Field(min_length=3, max_length=5)
    hydration_tip: str = Field(min_length=1, max_length=240)
    safety_note: str = Field(min_length=1, max_length=400)


class ExerciseGuideRequest(BaseModel):
    context: str = Field(default="", max_length=400)

    @field_validator("context")
    @classmethod
    def trim_context(cls, value: str) -> str:
        return value.strip()


class ExerciseGuideContent(BaseModel):
    overview: str = Field(min_length=1, max_length=500)
    muscles: list[str] = Field(min_length=1, max_length=8)
    steps: list[str] = Field(min_length=3, max_length=8)
    common_mistakes: list[str] = Field(min_length=1, max_length=6)
    modifications: list[str] = Field(min_length=1, max_length=6)
    safety_note: str = Field(min_length=1, max_length=400)
