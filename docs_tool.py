"""Google Docs tool — append text to a document."""

from googleapiclient.discovery import build

from auth import get_credentials


def append_to_doc(doc_id: str, content: str) -> dict:
    """Append text to the end of a Google Doc."""
    creds = get_credentials()
    service = build("docs", "v1", credentials=creds)

    document = service.documents().get(documentId=doc_id).execute()
    body_content = document.get("body", {}).get("content", [])

    if not body_content:
        raise ValueError(f"Document {doc_id} has no body content.")

    # Insert before the trailing newline of the document body.
    end_index = body_content[-1]["endIndex"] - 1

    requests = [
        {
            "insertText": {
                "location": {"index": end_index},
                "text": content,
            }
        }
    ]

    return (
        service.documents()
        .batchUpdate(documentId=doc_id, body={"requests": requests})
        .execute()
    )
