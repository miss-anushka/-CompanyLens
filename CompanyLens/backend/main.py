"""FastAPI endpoints for the CompanyLens backend."""

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.staticfiles import StaticFiles

if __package__:
    from .data_loader import DEFAULT_CSV, load_companies
    from .filters import get_filter_options
    from .recovery import search_with_recovery
    from .search_engine import SearchEngine
else:
    from data_loader import DEFAULT_CSV, load_companies
    from filters import get_filter_options
    from recovery import search_with_recovery
    from search_engine import SearchEngine


def create_app(csv_path=None):
    """Create the API, initializing data once at application startup."""

    @asynccontextmanager
    async def lifespan(app):
        path = Path(csv_path or os.getenv("COMPANYLENS_CSV") or DEFAULT_CSV)
        companies = load_companies(path)

        app.state.engine = SearchEngine(companies)
        app.state.filter_options = get_filter_options(companies)
        app.state.stats = {
            "total": len(companies),
            "active": sum(r["status"].casefold() == "active" for r in companies),
            "states": len(app.state.filter_options["states"]),
            "historical_names": sum(bool(r["old_name"]) for r in companies)
        }
        yield

    app = FastAPI(
        title="CompanyLens API",
        description="Search the supplied corporate directory using exact, prefix and fuzzy matching.",
        version="1.0.0",
        lifespan=lifespan
    )

    @app.get("/api/health")
    def health(request: Request):
        return {"status": "ok", "company_count": len(request.app.state.engine.store)}

    @app.get("/api/stats")
    def stats(request: Request):
        return request.app.state.stats

    @app.get("/api/filters")
    def filters(request: Request):
        return request.app.state.filter_options

    @app.get("/api/search")
    def search(
        request: Request,
        q: str = Query(default="", max_length=160),
        state: str | None = Query(default=None, max_length=80),
        status: str | None = Query(default=None, max_length=80),
        sort: Literal["relevance", "az", "newest", "capital"] = "relevance",
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=9, ge=1, le=100)
    ):
        response = search_with_recovery(
            request.app.state.engine, q, state=state, status=status
        )

        results = response["results"]

        if sort == "az":
            results.sort(key=lambda m: (
                m["record"]["name"].casefold(), m["record"]["company_number"]
            ))
        elif sort == "newest":
            results.sort(key=lambda m: (
                m["record"]["incorporated"], m["record"]["company_number"]
            ), reverse=True)
        elif sort == "capital":
            results.sort(key=lambda m: (
                -m["record"]["paid_up_capital_inr"], m["record"]["company_number"]
            ))

        total = response["total"]
        total_pages = (total + page_size - 1) // page_size
        # Clamp the page when a newly selected filter reduces the result count.
        page = min(page, max(1, total_pages))
        start = (page - 1) * page_size

        return {
            **response,
            "results": results[start:start + page_size],
            "query": q,
            "state": state,
            "status": status,
            "sort": sort,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages
        }

    @app.get("/api/autocomplete")
    def autocomplete(
        request: Request,
        q: str = Query(default="", max_length=160),
        limit: int = Query(default=6, ge=1, le=20)
    ):
        suggestions = request.app.state.engine.autocomplete(q, limit=limit)
        return {"query": q, "suggestions": suggestions}

    @app.get("/api/company/{company_number}")
    def company_details(request: Request, company_number: str):
        record = request.app.state.engine.store.get_by_number(company_number)
        if record is None:
            raise HTTPException(status_code=404, detail="Company number not found.")
        return record

    @app.get("/api/compare")
    def compare(
        request: Request,
        numbers: list[str] = Query(..., min_length=2, max_length=3)
    ):
        numbers = [number.strip().upper() for number in numbers]

        if len(set(numbers)) != len(numbers):
            raise HTTPException(
                status_code=400, detail="Select distinct company numbers."
            )

        store = request.app.state.engine.store
        records = []
        missing = []
        for number in numbers:
            record = store.get_by_number(number)
            if record is None:
                missing.append(number)
            else:
                records.append(record)

        if missing:
            raise HTTPException(
                status_code=404,
                detail={"message": "Company numbers not found.", "numbers": missing}
            )

        return {"count": len(records), "companies": records}

    # Mount last so API endpoints and interactive documentation take priority.
    frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")

    return app


app = create_app()
