"""Code review ka API server.

Use: uvicorn app:app --host 127.0.0.1 --port 8000
"""

import logging
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, field_validator

from review import MissingKeyError, ReviewError, review_code, split_lines

MAX_CODE_CHARS = 50_000

logger = logging.getLogger("uvicorn.error")  # server ke terminal me dikhta hai
app = FastAPI(title="AI Code Reviewer")


class ReviewRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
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
    filename: str
    issues: list[Issue]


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
    return ReviewResponse(filename=request.filename, issues=issues)
