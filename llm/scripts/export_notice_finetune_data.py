"""Export MongoDB notice records as completion examples for the custom GPT.

The exporter is intentionally read-only.  It uses ``raw_text`` as the input
and the canonical fields in ``structured_data`` as the target JSON.  Records
that cannot provide a trustworthy target are skipped and counted instead of
being filled with guessed values.

Run from the repository root, for example::

    MONGO_URI='mongodb+srv://...' \
      python -m llm.scripts.export_notice_finetune_data \
      --output datasets/notice_finetune.train.jsonl

The generated ``text`` field is a prompt followed by the target JSON and an
end-of-text marker.  This matches the project's decoder-only GPT training
format and is not an OpenAI fine-tuning file format.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Iterable, Iterator, Mapping


DATABASE_NAME = "university_assistant"
COLLECTION_NAME = "university_documents"
ALLOWED_NOTICE_TYPES = {
    "Examination",
    "Admission",
    "Scholarship",
    "Discipline",
    "Administrative",
    "Academic Calendar",
    "General",
}

# Keep this order aligned with backend/Module2/schema.py.  Stable field order
# makes the target easier for a small decoder-only model to learn.
TARGET_FIELDS = (
    "notice_type",
    "title",
    "reference_no",
    "issue_date",
    "target_audience",
    "important_dates",
    "fees",
    "action_required",
    "required_documents",
    "key_points",
    "issued_by",
    "summary",
)

PROMPT_PREFIX = """You are UniAI, an assistant that extracts official university notices.
Read the notice text below and return exactly one valid JSON object.
Use exactly these fields and no additional fields:
notice_type, title, reference_no, issue_date, target_audience,
important_dates, fees, action_required, required_documents, key_points,
issued_by, summary.
Use null when a scalar value is not stated. Use [] when a list has no stated
items. Do not infer or invent facts. Preserve dates, amounts, names, and
requirements as written in the notice.

NOTICE_TEXT:
<notice>
"""
PROMPT_SUFFIX = """
</notice>

STRUCTURED_OUTPUT:
"""
DEFAULT_NOTICE_CHUNK_CHARS = 2500


class InvalidNotice(ValueError):
    """Raised when a MongoDB record cannot produce a reliable training pair."""


def _text(value: Any, field: str, *, required: bool = False) -> str | None:
    if value is None:
        if required:
            raise InvalidNotice(f"missing {field}")
        return None
    if isinstance(value, bool):
        raise InvalidNotice(f"{field} must be text")
    if isinstance(value, (Mapping, list, tuple, set)):
        raise InvalidNotice(f"{field} must be scalar text")
    result = str(value).strip()
    if not result and required:
        raise InvalidNotice(f"empty {field}")
    return result or None


def _text_list(value: Any, field: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise InvalidNotice(f"{field} must be a list")
    result = []
    for item in value:
        item_text = _text(item, field, required=True)
        result.append(item_text)
    return result


def _date_pair(value: Any) -> dict[str, str | None]:
    if value is None:
        value = {}
    if not isinstance(value, Mapping):
        raise InvalidNotice("important_dates must be an object")
    return {
        "start_date": _text(value.get("start_date"), "important_dates.start_date"),
        "last_date": _text(value.get("last_date"), "important_dates.last_date"),
    }


def _fees(value: Any) -> dict[str, str | None]:
    if value is None:
        value = {}
    if not isinstance(value, Mapping):
        raise InvalidNotice("fees must be an object")
    fee_type = _text(value.get("type"), "fees.type")
    allowed_types = {
        "application", "admission", "registration", "examination",
        "tuition", "processing", "counselling", "other",
    }
    if fee_type is not None and fee_type not in allowed_types:
        raise InvalidNotice("fees.type has an unsupported value")
    return {
        "amount": _text(value.get("amount"), "fees.amount"),
        "currency": _text(value.get("currency"), "fees.currency"),
        "type": fee_type,
    }


def canonical_target(structured_data: Mapping[str, Any]) -> dict[str, Any]:
    """Return a schema-shaped, JSON-safe target or raise ``InvalidNotice``."""
    if not isinstance(structured_data, Mapping):
        raise InvalidNotice("structured_data must be an object")

    notice_type = _text(structured_data.get("notice_type"), "notice_type", required=True)
    if notice_type not in ALLOWED_NOTICE_TYPES:
        raise InvalidNotice("notice_type has an unsupported value")

    target = {
        "notice_type": notice_type,
        "title": _text(structured_data.get("title"), "title", required=True),
        "reference_no": _text(structured_data.get("reference_no"), "reference_no"),
        "issue_date": _text(structured_data.get("issue_date"), "issue_date"),
        "target_audience": _text(
            structured_data.get("target_audience"), "target_audience"
        ),
        "important_dates": _date_pair(structured_data.get("important_dates")),
        "fees": _fees(structured_data.get("fees")),
        "action_required": _text(
            structured_data.get("action_required"), "action_required"
        ),
        "required_documents": _text_list(
            structured_data.get("required_documents"), "required_documents"
        ),
        "key_points": _text_list(structured_data.get("key_points"), "key_points"),
        "issued_by": _text(structured_data.get("issued_by"), "issued_by"),
        "summary": _text(structured_data.get("summary"), "summary", required=True),
    }
    assert tuple(target) == TARGET_FIELDS
    return target


def make_prompt(raw_text: str) -> str:
    """Build the prompt used both for export and later inference."""
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise InvalidNotice("raw_text is empty")
    return PROMPT_PREFIX + raw_text.strip() + PROMPT_SUFFIX


def make_example(record: Mapping[str, Any], *, max_raw_chars: int | None = None) -> dict[str, Any]:
    """Convert one MongoDB record to a JSON-serializable fine-tuning example."""
    raw_text = record.get("raw_text")
    if not isinstance(raw_text, str) or len(raw_text.strip()) < 20:
        raise InvalidNotice("raw_text is missing or too short")
    if max_raw_chars is not None and len(raw_text) > max_raw_chars:
        raise InvalidNotice(f"raw_text exceeds max_raw_chars={max_raw_chars}")

    target = canonical_target(record.get("structured_data") or {})
    prompt = make_prompt(raw_text)
    completion = json.dumps(target, ensure_ascii=False, indent=2) + "\n<|endoftext|>"
    return {
        "notice_id": str(record.get("notice_id") or record.get("_id") or ""),
        "source_url": str(record.get("url") or ""),
        "prompt": prompt,
        "completion": completion,
        "text": prompt + completion,
    }


def split_notice_text(text: str, max_chars: int = DEFAULT_NOTICE_CHUNK_CHARS) -> list[str]:
    """Split like Module 2, preserving paragraph and line boundaries."""
    if max_chars < 1:
        raise ValueError("max_chars must be positive")
    chunks: list[str] = []
    current = ""
    paragraphs = re.split(r"\n\s*\n", text)
    for paragraph in paragraphs:
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        parts = paragraph.splitlines() if len(paragraph) > max_chars else [paragraph]
        for part in parts:
            part = part.strip()
            if not part:
                continue
            while len(part) > max_chars:
                if current:
                    chunks.append(current)
                    current = ""
                chunks.append(part[:max_chars])
                part = part[max_chars:]
            if not part:
                continue
            separator = "\n" if current else ""
            if len(current) + len(separator) + len(part) <= max_chars:
                current += separator + part
            else:
                if current:
                    chunks.append(current)
                current = part
    if current:
        chunks.append(current)
    return chunks


def make_chunk_examples(record: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Build map-stage examples from Module 2's aligned chunk labels."""
    raw_text = record.get("raw_text")
    chunk_targets = record.get("chunk_extractions")
    parent_id = str(record.get("notice_id") or record.get("_id") or "")
    if not parent_id:
        raise InvalidNotice("missing notice_id")
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise InvalidNotice("raw_text is empty")
    if not isinstance(chunk_targets, list) or not chunk_targets:
        raise InvalidNotice("missing chunk_extractions")

    chunks = split_notice_text(raw_text)
    if len(chunks) != len(chunk_targets):
        raise InvalidNotice(
            f"chunk count mismatch: text={len(chunks)}, labels={len(chunk_targets)}"
        )

    examples = []
    for index, (chunk, target) in enumerate(zip(chunks, chunk_targets), start=1):
        chunk_record = dict(record)
        chunk_record.update(
            notice_id=f"{parent_id}::chunk-{index:03d}",
            raw_text=chunk,
            structured_data=target,
        )
        example = make_example(chunk_record)
        example.update(
            parent_notice_id=parent_id,
            chunk_index=index,
            chunk_count=len(chunks),
        )
        examples.append(example)
    return examples


def _token_count(text: str) -> int:
    try:
        import tiktoken
    except ImportError as error:  # pragma: no cover - dependency is project-managed
        raise RuntimeError("tiktoken is required for token-aware chunking") from error
    encoding = tiktoken.get_encoding("gpt2")
    return len(encoding.encode(text, allowed_special={"<|endoftext|>"}))


def split_name(notice_id: str, validation_fraction: float) -> str:
    """Assign a stable split without relying on MongoDB ordering or RNG state."""
    if not 0 <= validation_fraction < 1:
        raise ValueError("validation_fraction must be in [0, 1)")
    if validation_fraction == 0:
        return "train"
    bucket = int(hashlib.sha256(notice_id.encode("utf-8")).hexdigest()[:8], 16)
    return "validation" if bucket / 0x100000000 < validation_fraction else "train"


def _atomic_jsonl_write(path: Path, examples: Iterable[dict[str, Any]]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as temporary:
        temporary_path = Path(temporary.name)
        try:
            for example in examples:
                temporary.write(json.dumps(example, ensure_ascii=False) + "\n")
                count += 1
        except BaseException:
            temporary_path.unlink(missing_ok=True)
            raise
    os.replace(temporary_path, path)
    return count


def export_records(
    records: Iterable[Mapping[str, Any]],
    output: Path,
    validation_output: Path,
    *,
    validation_fraction: float = 0.15,
    max_raw_chars: int | None = None,
    chunk_long: bool = False,
    max_context_tokens: int = 4096,
) -> Counter[str]:
    """Write train/validation JSONL and return export counters."""
    if output.resolve() == validation_output.resolve():
        raise ValueError("output and validation_output must be different paths")
    if not 0 <= validation_fraction < 1:
        raise ValueError("validation_fraction must be in [0, 1)")
    if chunk_long and max_context_tokens < 1:
        raise ValueError("max_context_tokens must be positive")

    train: list[dict[str, Any]] = []
    validation: list[dict[str, Any]] = []
    stats: Counter[str] = Counter()
    seen: set[str] = set()

    def add_example(example: dict[str, Any], parent_id: str) -> None:
        split = split_name(parent_id, validation_fraction)
        if split == "validation":
            validation.append(example)
        else:
            train.append(example)

    for record in records:
        stats["seen"] += 1
        parent_id = str(record.get("notice_id") or record.get("_id") or "")
        if parent_id in seen:
            stats["skipped_duplicate_notice_id"] += 1
            continue
        if not parent_id:
            stats["skipped_missing_notice_id"] += 1
            continue
        try:
            example = make_example(record, max_raw_chars=max_raw_chars)
        except (InvalidNotice, TypeError, ValueError) as error:
            if not chunk_long:
                stats[f"skipped_{str(error).split(':', 1)[0].replace(' ', '_')}"] += 1
                continue
            try:
                chunk_examples = make_chunk_examples(record)
                if any(_token_count(item["text"]) > max_context_tokens for item in chunk_examples):
                    raise InvalidNotice(
                        f"a chunk exceeds max_context_tokens={max_context_tokens}"
                    )
            except (InvalidNotice, TypeError, ValueError, RuntimeError) as chunk_error:
                stats[f"skipped_{str(chunk_error).split(':', 1)[0].replace(' ', '_')}"] += 1
                continue
            seen.add(parent_id)
            for item in chunk_examples:
                add_example(item, parent_id)
            stats["chunked_notices"] += 1
            stats["chunk_examples"] += len(chunk_examples)
            continue

        if chunk_long and _token_count(example["text"]) > max_context_tokens:
            try:
                chunk_examples = make_chunk_examples(record)
                if any(_token_count(item["text"]) > max_context_tokens for item in chunk_examples):
                    raise InvalidNotice(
                        f"a chunk exceeds max_context_tokens={max_context_tokens}"
                    )
            except (InvalidNotice, TypeError, ValueError, RuntimeError) as chunk_error:
                stats[f"skipped_{str(chunk_error).split(':', 1)[0].replace(' ', '_')}"] += 1
                continue
            seen.add(parent_id)
            for item in chunk_examples:
                add_example(item, parent_id)
            stats["chunked_notices"] += 1
            stats["chunk_examples"] += len(chunk_examples)
            continue

        seen.add(parent_id)
        add_example(example, parent_id)

    train.sort(key=lambda item: item["notice_id"])
    validation.sort(key=lambda item: item["notice_id"])
    stats["train"] = _atomic_jsonl_write(output, train)
    stats["validation"] = _atomic_jsonl_write(validation_output, validation)
    return stats


def _mongo_records(
    uri: str,
    database: str,
    collection_name: str,
    *,
    include_review: bool,
    limit: int | None,
) -> Iterator[Mapping[str, Any]]:
    try:
        from pymongo import MongoClient
    except ImportError as error:  # pragma: no cover - depends on environment
        raise RuntimeError(
            "pymongo is required; install backend/requirements-api.txt first"
        ) from error

    from pymongo import ASCENDING

    statuses = ["processed", "review_required"] if include_review else ["processed"]
    client = MongoClient(uri, serverSelectionTimeoutMS=10000)
    try:
        cursor = (
            client[database][collection_name]
            .find(
                {
                    "status": {"$in": statuses},
                    "raw_text": {"$type": "string", "$ne": ""},
                    "structured_data": {"$type": "object"},
                },
                {
                    "_id": 0,
                    "notice_id": 1,
                    "url": 1,
                    "raw_text": 1,
                    "structured_data": 1,
                    "chunk_extractions": 1,
                },
            )
            .sort("notice_id", ASCENDING)
        )
        if limit is not None:
            cursor = cursor.limit(limit)
        yield from cursor
    finally:
        client.close()


def _default_validation_path(output: Path) -> Path:
    return output.with_name(f"{output.stem}.validation{output.suffix or '.jsonl'}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="training JSONL path")
    parser.add_argument(
        "--validation-output", type=Path,
        help="validation JSONL path (default: <output stem>.validation.jsonl)",
    )
    parser.add_argument("--mongo-uri", default=os.getenv("MONGO_URI"))
    parser.add_argument("--database", default=DATABASE_NAME)
    parser.add_argument("--collection", default=COLLECTION_NAME)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--include-review", action="store_true")
    parser.add_argument("--validation-fraction", type=float, default=0.15)
    parser.add_argument(
        "--max-raw-chars", type=int,
        help="skip long notices instead of truncating their source text",
    )
    parser.add_argument(
        "--chunk-long", action="store_true",
        help="replace over-context notices with aligned Module 2 chunk examples",
    )
    parser.add_argument(
        "--context-length", type=int, default=4096,
        help="maximum token length when --chunk-long is enabled (default: 4096)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if not args.mongo_uri:
        print("MONGO_URI is required (pass --mongo-uri or set the environment variable)", file=sys.stderr)
        return 2
    if args.limit is not None and args.limit < 1:
        print("--limit must be positive", file=sys.stderr)
        return 2
    if args.max_raw_chars is not None and args.max_raw_chars < 20:
        print("--max-raw-chars must be at least 20", file=sys.stderr)
        return 2

    validation_output = args.validation_output or _default_validation_path(args.output)
    if args.output.resolve() == validation_output.resolve():
        print("--output and --validation-output must be different paths", file=sys.stderr)
        return 2
    stats = export_records(
        _mongo_records(
            args.mongo_uri,
            args.database,
            args.collection,
            include_review=args.include_review,
            limit=args.limit,
        ),
        args.output,
        validation_output,
        validation_fraction=args.validation_fraction,
        max_raw_chars=args.max_raw_chars,
        chunk_long=args.chunk_long,
        max_context_tokens=args.context_length,
    )
    print(json.dumps({"output": str(args.output), "validation_output": str(validation_output), **stats}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
