"""Проверка входных данных (Pydantic). Всё, что прислал браузер, сначала проходит здесь."""
import json
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator

ZODIAC = Literal["", "aries", "taurus", "gemini", "cancer", "leo", "virgo", "libra", "scorpio", "sagittarius",
                 "capricorn", "aquarius", "pisces"]


class ProfileIn(BaseModel):
    name: str = Field(min_length=2, max_length=40)
    gender: Literal["м", "ж"]
    age: int = Field(ge=16, le=60)
    origin: str = Field(default="", max_length=60)
    university: str
    district: Optional[str] = None
    occupation: Literal["study", "study_work", "work"] = "study"
    hobbies: str = Field(default="", max_length=200)
    payment: Literal["parents", "work", "scholarship", "mixed"] = "parents"
    deposit_ok: bool = False
    budget: int = Field(ge=3000, le=100000)
    bedtime: int = Field(ge=21, le=28)        # 24 = полночь, 26 = 2 часа ночи
    cleanliness: int = Field(ge=1, le=5)
    smoking: bool = False
    ok_with_smoking: bool = False
    guests: int = Field(ge=1, le=5)
    noise: int = Field(ge=1, le=5)
    languages: list[str] = Field(min_length=1, max_length=10)
    interests: list[str] = Field(default_factory=list, max_length=12)
    room_share_max: int = Field(default=2, ge=1, le=3)
    transport: Literal["transit", "bike", "car", "ecar"] = "transit"
    pref_gender: Literal["any", "same"] = "any"
    pref_age_min: Optional[int] = Field(default=None, ge=16, le=60)
    pref_age_max: Optional[int] = Field(default=None, ge=16, le=60)
    zodiac: ZODIAC = ""
    avatar: dict = Field(default_factory=dict)
    about: str = Field(default="", max_length=500)
    telegram: str = Field(default="", pattern=r"^$|^@?[A-Za-z0-9_]{5,32}$")
    privacy_home: Literal["all", "friends", "nobody"] = "friends"

    @field_validator("avatar")
    @classmethod
    def small_avatar(cls, v):
        allowed = {"skin", "hair", "hairColor", "eyes", "mouth", "acc", "bg"}
        return {k: int(x) for k, x in v.items() if k in allowed and isinstance(x, int) and 0 <= x < 20}

    def to_row(self) -> dict:
        d = self.model_dump()
        d["languages"] = "|".join(sorted({x.strip() for x in self.languages if x.strip()}))
        d["interests"] = "|".join(sorted({x.strip() for x in self.interests if x.strip()}))
        d["smoking"], d["ok_with_smoking"] = int(self.smoking), int(self.ok_with_smoking or self.smoking)
        d["deposit_ok"] = int(self.deposit_ok)
        d["telegram"] = self.telegram.lstrip("@")
        d["avatar"] = json.dumps(self.avatar)
        return d


class RegisterIn(ProfileIn):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class EmailIn(BaseModel):
    email: EmailStr


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class PartyIn(BaseModel):
    name: str = Field(min_length=2, max_length=40)
    description: str = Field(default="", max_length=300)
    size_max: int = Field(ge=2, le=10)
    budget_pp: Optional[int] = Field(default=None, ge=3000, le=100000)
    university: Optional[str] = None
    district: Optional[str] = None
    is_open: bool = True
    gender: Literal["any", "м", "ж"] = "any"   # «только девушки» / «только парни» / неважно


class UserRef(BaseModel):
    user_id: int


class LidIn(BaseModel):
    lid: str = Field(max_length=20)


class VoteIn(LidIn):
    vote: Literal[-1, 0, 1]


class MessageIn(BaseModel):
    body: str = Field(default="", max_length=1000)
    attach_type: Optional[Literal["listing", "party"]] = None
    attach_id: Optional[str] = Field(default=None, max_length=20)


class PostIn(BaseModel):
    body: str = Field(min_length=10, max_length=400)
    as_party: bool = False


class ListingIn(BaseModel):
    kind: Literal["apartment", "house"] = "apartment"
    lat: float = Field(ge=42.75, le=42.97)
    lon: float = Field(ge=74.45, le=74.80)
    rooms: int = Field(ge=1, le=10)
    area: float = Field(ge=10, le=500)
    floor: int = Field(ge=1, le=40)
    total_floors: int = Field(ge=1, le=40)
    renovation: Literal["без ремонта", "косметический", "евроремонт"]
    furnished: bool
    price: int = Field(ge=1000, le=1_000_000)
    description: str = Field(default="", max_length=2000)
    contact: str = Field(default="", max_length=100)
    url: Optional[str] = Field(default=None, max_length=300)
    account_age_days: Optional[int] = Field(default=None, ge=0, le=10000)
    # условия от хозяина (форма «Сдать жильё»)
    address: str = Field(default="", max_length=150)
    max_people: Optional[int] = Field(default=None, ge=1, le=10)
    utilities: bool = False                       # коммуналка включена в цену
    deposit: int = Field(default=0, ge=0, le=1_000_000)   # залог, 0 = без залога

    @field_validator("url")
    @classmethod
    def http_only(cls, v):
        if v and not v.startswith(("http://", "https://")):
            raise ValueError("ссылка должна начинаться с http:// или https://")
        return v or None
