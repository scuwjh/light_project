from dataclasses import dataclass


VALID_PLAN_MODES = {"fixed_concurrency", "timeline"}


@dataclass(slots=True)
class RequestProfile:
    max_tokens: int
    temperature: float
    top_p: float
    top_k: int
    min_p: float
    repetition_penalty: float
    stop: list[str]
    stream: bool
    skip_special_tokens: bool

    def to_dict(self) -> dict:
        return {
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "top_p": self.top_p,
            "top_k": self.top_k,
            "min_p": self.min_p,
            "repetition_penalty": self.repetition_penalty,
            "stop": list(self.stop),
            "stream": self.stream,
            "skip_special_tokens": self.skip_special_tokens,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "RequestProfile":
        return cls(
            max_tokens=data["max_tokens"],
            temperature=data["temperature"],
            top_p=data["top_p"],
            top_k=data["top_k"],
            min_p=data["min_p"],
            repetition_penalty=data["repetition_penalty"],
            stop=list(data["stop"]),
            stream=data["stream"],
            skip_special_tokens=data["skip_special_tokens"],
        )


@dataclass(slots=True)
class PlanMetadata:
    plan_id: str
    plan_version: str
    created_at: str
    mode: str
    schedule_config: dict
    request_profiles: dict[str, RequestProfile]
    dataset_id: str | None = None
    request_file: str | None = None

    def __post_init__(self) -> None:
        if self.mode not in VALID_PLAN_MODES:
            raise ValueError(f"Unsupported plan mode: {self.mode}")
        if not self.request_profiles:
            raise ValueError("request_profiles must not be empty")
        if self.mode == "fixed_concurrency":
            if "concurrency" not in self.schedule_config:
                raise ValueError("fixed_concurrency requires concurrency")
        if self.mode == "timeline":
            required_keys = {"batch_size", "interval_ms"}
            if not required_keys.issubset(self.schedule_config):
                raise ValueError("timeline requires batch_size and interval_ms")

    def to_dict(self) -> dict:
        data = {
            "plan_id": self.plan_id,
            "plan_version": self.plan_version,
            "created_at": self.created_at,
            "mode": self.mode,
            "schedule_config": self.schedule_config,
            "request_profiles": {
                profile_id: profile.to_dict()
                for profile_id, profile in self.request_profiles.items()
            },
        }
        if self.dataset_id is not None:
            data["dataset_id"] = self.dataset_id
        if self.request_file is not None:
            data["request_file"] = self.request_file
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "PlanMetadata":
        request_profiles = {
            profile_id: RequestProfile.from_dict(profile_data)
            for profile_id, profile_data in data["request_profiles"].items()
        }
        return cls(
            plan_id=data["plan_id"],
            plan_version=data["plan_version"],
            created_at=data["created_at"],
            mode=data["mode"],
            schedule_config=data["schedule_config"],
            request_profiles=request_profiles,
            dataset_id=data.get("dataset_id"),
            request_file=data.get("request_file"),
        )


@dataclass(slots=True)
class PlannedRequest:
    request_id: str
    profile_id: str
    data_id: str
    prompt: str

    def to_dict(self) -> dict:
        return {
            "request_id": self.request_id,
            "profile_id": self.profile_id,
            "data_id": self.data_id,
            "prompt": self.prompt,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "PlannedRequest":
        return cls(
            request_id=data["request_id"],
            profile_id=data["profile_id"],
            data_id=data["data_id"],
            prompt=data["prompt"],
        )
