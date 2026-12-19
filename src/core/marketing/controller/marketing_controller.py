from __future__ import annotations

from typing import Optional

from another_fastapi_jwt_auth import AuthJWT
from another_fastapi_jwt_auth.exceptions import MissingTokenError
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from core.marketing.service.marketing_service import MarketingService
from core.user.service.user_service import UserService
from utilities.dbconfig import SessionLocal

import jwt


def validate_token(authjwt: AuthJWT = Depends()):
    try:
        authjwt.jwt_required()
        return authjwt
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired. Please log in again.")
    except MissingTokenError:
        raise HTTPException(status_code=401, detail="No token found. Please log in again.")
    except Exception as exc:
        raise HTTPException(status_code=401, detail=f"Invalid token: {exc}")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def current_user_id(authjwt: AuthJWT, db: Session) -> str:
    email = authjwt.get_jwt_subject()
    user = UserService(db).get_current_user(email)
    return user.id


marketing_routes = APIRouter()


class BusinessUpdate(BaseModel):
    name: Optional[str] = None
    market: Optional[str] = None
    store_url: Optional[str] = None
    tagline: Optional[str] = None
    description: Optional[str] = None
    voice: Optional[str] = None
    audience: Optional[str] = None
    objectives: Optional[str] = None
    restrictions: Optional[str] = None
    social_accounts: Optional[dict] = None
    flow_mode: Optional[str] = None
    gate_generation: Optional[bool] = None
    gate_posting: Optional[bool] = None
    content_source: Optional[str] = None
    strategy_count: Optional[int] = None
    trigger_weekday: Optional[int] = None
    trigger_hour: Optional[int] = None
    trigger_minute: Optional[int] = None
    sms_phone: Optional[str] = None


class PackageWrite(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    category_code: str = ""
    level: str = ""
    description: str = ""
    contents: str = ""
    audience: str = ""
    price_ghs: Optional[float] = None
    photo_url: str = ""
    available: bool = False


class PackagePatch(BaseModel):
    name: Optional[str] = None
    category_code: Optional[str] = None
    level: Optional[str] = None
    description: Optional[str] = None
    contents: Optional[str] = None
    audience: Optional[str] = None
    price_ghs: Optional[float] = None
    photo_url: Optional[str] = None
    available: Optional[bool] = None


class IdeaDecision(BaseModel):
    action: str
    note: str = ""


class TaskOpen(BaseModel):
    path: str
    assignee: str = ""


class VideoSubmit(BaseModel):
    video_url: str
    caption: str = ""


class VersionReview(BaseModel):
    action: str
    note: str = ""
    caption: Optional[str] = None


class PublishRequest(BaseModel):
    publish_now: bool = True


class ZernioConnect(BaseModel):
    api_key: str = Field(min_length=8, max_length=400)


class MetricsWrite(BaseModel):
    views: Optional[int] = None
    likes: Optional[int] = None
    comments: Optional[int] = None
    shares: Optional[int] = None
    saves: Optional[int] = None
    clicks: Optional[int] = None
    enquiries: Optional[int] = None


def _call(fn):
    try:
        return fn()
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@marketing_routes.get("/analytics")
def get_analytics(authjwt: AuthJWT = Depends(validate_token), db: Session = Depends(get_db)):
    user_id = current_user_id(authjwt, db)
    MarketingService(db).ensure(user_id)
    return _call(lambda: MarketingService(db).analytics(user_id))


class AnalyticsClear(BaseModel):
    id: str = Field(min_length=1, max_length=300)


@marketing_routes.post("/analytics/clear")
def clear_analytics(
    payload: AnalyticsClear,
    authjwt: AuthJWT = Depends(validate_token),
    db: Session = Depends(get_db),
):
    user_id = current_user_id(authjwt, db)
    return _call(lambda: MarketingService(db).clear_analytics_post(user_id, payload.id))


@marketing_routes.post("/agents/personal")
def open_personal(authjwt: AuthJWT = Depends(validate_token), db: Session = Depends(get_db)):
    user_id = current_user_id(authjwt, db)
    return _call(lambda: MarketingService(db).open_personal(user_id))


@marketing_routes.post("/agents/{agent_id}/activate")
def activate_agent(
    agent_id: str,
    authjwt: AuthJWT = Depends(validate_token),
    db: Session = Depends(get_db),
):
    user_id = current_user_id(authjwt, db)
    return _call(lambda: MarketingService(db).activate_agent(user_id, agent_id))


@marketing_routes.post("/zernio")
def connect_zernio(
    payload: ZernioConnect,
    authjwt: AuthJWT = Depends(validate_token),
    db: Session = Depends(get_db),
):
    user_id = current_user_id(authjwt, db)
    MarketingService(db).ensure(user_id)
    return _call(lambda: MarketingService(db).connect_zernio(user_id, payload.api_key))


@marketing_routes.delete("/zernio/{index}")
def disconnect_zernio(
    index: int,
    authjwt: AuthJWT = Depends(validate_token),
    db: Session = Depends(get_db),
):
    user_id = current_user_id(authjwt, db)
    MarketingService(db).ensure(user_id)
    return _call(lambda: MarketingService(db).disconnect_zernio(user_id, index))


@marketing_routes.get("/workspace")
def get_workspace(authjwt: AuthJWT = Depends(validate_token), db: Session = Depends(get_db)):
    user_id = current_user_id(authjwt, db)
    return MarketingService(db).workspace(user_id)


@marketing_routes.patch("/business")
def patch_business(
    payload: BusinessUpdate,
    authjwt: AuthJWT = Depends(validate_token),
    db: Session = Depends(get_db),
):
    user_id = current_user_id(authjwt, db)
    MarketingService(db).ensure(user_id)
    return _call(lambda: MarketingService(db).update_business(user_id, payload.model_dump(exclude_unset=True)))


@marketing_routes.post("/catalog")
def post_package(
    payload: PackageWrite,
    authjwt: AuthJWT = Depends(validate_token),
    db: Session = Depends(get_db),
):
    user_id = current_user_id(authjwt, db)
    MarketingService(db).ensure(user_id)
    return _call(lambda: MarketingService(db).add_package(user_id, payload.model_dump()))


@marketing_routes.patch("/catalog/{package_id}")
def patch_package(
    package_id: str,
    payload: PackagePatch,
    authjwt: AuthJWT = Depends(validate_token),
    db: Session = Depends(get_db),
):
    user_id = current_user_id(authjwt, db)
    return _call(
        lambda: MarketingService(db).update_package(
            user_id, package_id, payload.model_dump(exclude_unset=True)
        )
    )


@marketing_routes.delete("/catalog/{package_id}")
def delete_package(
    package_id: str,
    authjwt: AuthJWT = Depends(validate_token),
    db: Session = Depends(get_db),
):
    user_id = current_user_id(authjwt, db)
    return _call(lambda: MarketingService(db).delete_package(user_id, package_id))


class StrategyRun(BaseModel):
    owner_note: str = ""
    replace: bool = False


class OwnerStrategy(BaseModel):
    note: str = Field(min_length=20, max_length=8000)


class StepUpdate(BaseModel):
    status: str


class IdeaScore(BaseModel):
    score: int = Field(ge=1, le=5)
    note: str = ""


@marketing_routes.post("/strategy")
def add_owner_strategy(
    payload: OwnerStrategy,
    authjwt: AuthJWT = Depends(validate_token),
    db: Session = Depends(get_db),
):
    user_id = current_user_id(authjwt, db)
    MarketingService(db).ensure(user_id)
    return _call(lambda: MarketingService(db).add_owner_strategy(user_id, payload.model_dump()))


@marketing_routes.post("/strategy/run")
def run_strategy(
    payload: StrategyRun | None = None,
    authjwt: AuthJWT = Depends(validate_token),
    db: Session = Depends(get_db),
):
    user_id = current_user_id(authjwt, db)
    MarketingService(db).ensure(user_id)
    note = payload.owner_note if payload else ""
    replace = payload.replace if payload else False
    return _call(lambda: MarketingService(db).run_strategy(user_id, owner_note=note, replace=replace))


@marketing_routes.delete("/ideas/{idea_id}")
def delete_idea(
    idea_id: str,
    authjwt: AuthJWT = Depends(validate_token),
    db: Session = Depends(get_db),
):
    user_id = current_user_id(authjwt, db)
    return _call(lambda: MarketingService(db).delete_idea(user_id, idea_id))


@marketing_routes.post("/ideas/{idea_id}/decision")
def decide_idea(
    idea_id: str,
    payload: IdeaDecision,
    authjwt: AuthJWT = Depends(validate_token),
    db: Session = Depends(get_db),
):
    user_id = current_user_id(authjwt, db)
    return _call(lambda: MarketingService(db).decide_idea(user_id, idea_id, payload.action, payload.note))


@marketing_routes.post("/ideas/{idea_id}/score")
def score_idea(
    idea_id: str,
    payload: IdeaScore,
    authjwt: AuthJWT = Depends(validate_token),
    db: Session = Depends(get_db),
):
    user_id = current_user_id(authjwt, db)
    return _call(lambda: MarketingService(db).score_idea(user_id, idea_id, payload.score, payload.note))


@marketing_routes.post("/ideas/{idea_id}/tasks")
def open_task(
    idea_id: str,
    payload: TaskOpen,
    authjwt: AuthJWT = Depends(validate_token),
    db: Session = Depends(get_db),
):
    user_id = current_user_id(authjwt, db)
    return _call(lambda: MarketingService(db).open_task(user_id, idea_id, payload.path, payload.assignee))


@marketing_routes.post("/ideas/{idea_id}/steps/{step_id}")
def update_step(
    idea_id: str,
    step_id: str,
    payload: StepUpdate,
    authjwt: AuthJWT = Depends(validate_token),
    db: Session = Depends(get_db),
):
    user_id = current_user_id(authjwt, db)
    return _call(lambda: MarketingService(db).update_step(user_id, idea_id, step_id, payload.status))


@marketing_routes.post("/tasks/{task_id}/video")
def upload_task_video(
    task_id: str,
    file: UploadFile = File(...),
    authjwt: AuthJWT = Depends(validate_token),
    db: Session = Depends(get_db),
):
    user_id = current_user_id(authjwt, db)
    return _call(
        lambda: MarketingService(db).attach_video(
            user_id,
            task_id,
            file.file,
            file.filename or "video.mp4",
            file.content_type or "",
        )
    )


@marketing_routes.post("/tasks/{task_id}/continue")
def continue_task(
    task_id: str,
    authjwt: AuthJWT = Depends(validate_token),
    db: Session = Depends(get_db),
):
    user_id = current_user_id(authjwt, db)
    return _call(lambda: MarketingService(db).continue_task(user_id, task_id))


@marketing_routes.post("/tasks/{task_id}/submit")
def submit_video(
    task_id: str,
    payload: VideoSubmit,
    authjwt: AuthJWT = Depends(validate_token),
    db: Session = Depends(get_db),
):
    user_id = current_user_id(authjwt, db)
    return _call(lambda: MarketingService(db).submit_video(user_id, task_id, payload.video_url, payload.caption))


@marketing_routes.post("/versions/{version_id}/review")
def review_version(
    version_id: str,
    payload: VersionReview,
    authjwt: AuthJWT = Depends(validate_token),
    db: Session = Depends(get_db),
):
    user_id = current_user_id(authjwt, db)
    return _call(
        lambda: MarketingService(db).review_version(
            user_id, version_id, payload.action, payload.note, payload.caption
        )
    )


@marketing_routes.api_route("/videos/{version_id}.mp4", methods=["GET", "HEAD"])
def published_video(version_id: str, request: Request, db: Session = Depends(get_db)):
    from core.marketing.model.marketing import ContentVersion
    from core.marketing.video_publish import video_body, video_head

    row = db.query(ContentVersion).filter(ContentVersion.id == version_id).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Video not found")
    try:
        if request.method == "HEAD":
            status, headers = video_head(version_id)
            return Response(status_code=status, headers=headers)
        status, headers, body = video_body(version_id, request.headers.get("range"))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="Video not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=416, detail=str(exc)) from exc
    return StreamingResponse(body, status_code=status, headers=headers, media_type="video/mp4")


@marketing_routes.post("/versions/{version_id}/publish")
def publish_version(
    version_id: str,
    payload: PublishRequest,
    authjwt: AuthJWT = Depends(validate_token),
    db: Session = Depends(get_db),
):
    user_id = current_user_id(authjwt, db)
    return _call(lambda: MarketingService(db).publish_version(user_id, version_id, payload.publish_now))


@marketing_routes.post("/jobs/{job_id}/metrics")
def write_metrics(
    job_id: str,
    payload: MetricsWrite,
    authjwt: AuthJWT = Depends(validate_token),
    db: Session = Depends(get_db),
):
    user_id = current_user_id(authjwt, db)
    return _call(lambda: MarketingService(db).record_metrics(user_id, job_id, payload.model_dump()))


@marketing_routes.post("/lessons")
def write_lesson(authjwt: AuthJWT = Depends(validate_token), db: Session = Depends(get_db)):
    user_id = current_user_id(authjwt, db)
    return _call(lambda: MarketingService(db).write_lesson(user_id))
