"""FastAPI server exposing Google Docs and Gmail tools."""

import json
import os
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from auth import is_production
from docs_tool import append_to_doc
from gmail_tool import create_email_draft

app = FastAPI(
    title="Google MCP Server",
    description="Append to Google Docs and create Gmail drafts.",
    version="1.0.0",
)


class AppendDocRequest(BaseModel):
    doc_id: str = Field(..., description="Google Doc ID from the document URL")
    content: str = Field(..., description="Text to append to the document")


class CreateDraftRequest(BaseModel):
    to: str = Field(..., description="Recipient email address")
    subject: str = Field(..., description="Email subject line")
    body: str = Field(..., description="Plain-text email body")
    html_body: str | None = Field(None, description="Optional HTML email body")


def verify_api_key(
    x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
) -> None:
    """Require X-API-Key in production; optional locally when API_KEY is set."""
    expected = os.getenv("API_KEY")
    if is_production():
        if not expected:
            raise HTTPException(
                status_code=500,
                detail="API_KEY must be set in production.",
            )
        if x_api_key != expected:
            raise HTTPException(
                status_code=401,
                detail="Invalid or missing API key.",
            )
    elif expected and x_api_key != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing API key.")


def require_approval(action_name: str, payload: dict[str, Any]) -> None:
    """Log action; prompt in local dev unless REQUIRE_APPROVAL=false."""
    print(f"\nAction: {action_name}")
    print(f"Payload: {json.dumps(payload, indent=2)}")

    if is_production() or os.getenv("REQUIRE_APPROVAL", "").lower() == "false":
        return

    response = input("Approve? (y/n): ").strip().lower()
    if response != "y":
        raise HTTPException(status_code=403, detail="Action rejected by user.")


@app.post("/append_to_doc", dependencies=[Depends(verify_api_key)])
def append_to_doc_endpoint(request: AppendDocRequest) -> dict[str, Any]:
    """Append content to a Google Doc after approval."""
    payload = request.model_dump()
    require_approval("append_to_doc", payload)

    try:
        result = append_to_doc(doc_id=request.doc_id, content=request.content)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {"status": "success", "result": result}


@app.post("/create_email_draft", dependencies=[Depends(verify_api_key)])
def create_email_draft_endpoint(request: CreateDraftRequest) -> dict[str, Any]:
    """Create a Gmail draft after approval."""
    payload = request.model_dump()
    require_approval("create_email_draft", payload)

    try:
        result = create_email_draft(
            to=request.to,
            subject=request.subject,
            body=request.body,
            html_body=request.html_body,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {"status": "success", "result": result}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8000"))
    host = "0.0.0.0" if is_production() else "127.0.0.1"
    uvicorn.run("server:app", host=host, port=port, reload=False)
