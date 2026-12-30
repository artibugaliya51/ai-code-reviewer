"""Code review ka API server.

Use: uvicorn app:app --host 127.0.0.1 --port 8000
"""

import logging
from datetime import datetime
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

import db
from review import MissingKeyError, ReviewError, get_model, review_code, split_lines

MAX_CODE_CHARS = 50_000

logger = logging.getLogger("uvicorn.error")  # server ke terminal me dikhta hai
app = FastAPI(title="AI Code Reviewer")


class ReviewRequest(BaseModel):
    # PostgreSQL text me NUL (\x00) nahi rakh sakta, isliye pehle hi mana.
    filename: str = Field(min_length=1, max_length=255, pattern=r"^[^\x00]+$")
    code: str = Field(max_length=MAX_CODE_CHARS)

    @field_validator("code")
    @classmethod
    def code_khaali_na_ho(cls, code):
        if not code.strip():
            raise ValueError("code khaali hai")
        return code


class Issue(BaseModel):
    line: int | None  # None: Gemini ne aisi line batayi jo file me hai hi nahi
    severity: Literal["high", "medium", "low"]
    problem: str
    fix: str


class ReviewResponse(BaseModel):
    id: int
    filename: str
    issues: list[Issue]


class SavedReview(BaseModel):
    id: int
    filename: str
    model: str
    created_at: datetime


class SavedReviewDetail(SavedReview):
    issues: list[Issue]


@app.exception_handler(db.DatabaseError)
def database_fail(request: Request, error: db.DatabaseError):
    logger.error("Database fail: %s", error)
    return JSONResponse({"detail": "Database abhi uplabdh nahi hai."}, status_code=503)


@app.get("/health")
def health():
    return {"status": "ok"}


# Gemini call blocking hai. Normal def ko FastAPI alag thread me chalata hai,
# isliye ek review ke dauraan server baaki requests ka jawab deta rehta hai.
@app.post("/review")
def review(request: ReviewRequest) -> ReviewResponse:
    try:
        issues = review_code(request.code)
    except MissingKeyError as error:
        logger.error("%s", error)
        raise HTTPException(500, "Server me API key set nahi hai.") from None
    except ReviewError as error:
        # Asli wajah sirf server ke log me, bhejne wale ko nahi.
        logger.error("%s", error)
        raise HTTPException(
            502, "Gemini se sahi jawab nahi mila. Thodi der baad koshish karo."
        ) from None

    total_lines = len(split_lines(request.code))
    for issue in issues:
        if not 1 <= issue["line"] <= total_lines:
            issue["line"] = None

    # Sirf result save hota hai, bheja hua code nahi.
    review_id = db.save_review(request.filename, get_model(), issues)
    return ReviewResponse(id=review_id, filename=request.filename, issues=issues)


@app.get("/reviews")
def reviews(limit: Annotated[int, Query(ge=1, le=100)] = 20) -> list[SavedReview]:
    return db.list_reviews(limit)


@app.get("/reviews/{review_id}")
def saved_review(review_id: int) -> SavedReviewDetail:
    found = db.get_review(review_id)
    if found is None:
        raise HTTPException(404, "Yeh review nahi mila.")
    return found
