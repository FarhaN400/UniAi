import json

import pytest

from llm.scripts.export_notice_finetune_data import (
    InvalidNotice,
    canonical_target,
    export_records,
    make_chunk_examples,
    make_example,
    split_notice_text,
    split_name,
)


def record(notice_id="notice-1"):
    return {
        "notice_id": notice_id,
        "url": "https://makautwb.ac.in/example.pdf",
        "raw_text": "Official notice text with enough content for export.",
        "structured_data": {
            "notice_type": "Admission",
            "title": "Admission notice",
            "reference_no": "REF/1",
            "issue_date": "01-01-2026",
            "target_audience": "Applicants",
            "important_dates": {"start_date": None, "last_date": "31-01-2026"},
            "fees": {"amount": "500", "currency": "INR", "type": "application"},
            "action_required": "Apply online",
            "required_documents": ["Mark sheet"],
            "key_points": ["Submit the form before the deadline."],
            "issued_by": "University",
            "summary": "The notice announces admissions.",
            "field_added_later": "must not enter the target",
        },
    }


def test_canonical_target_has_only_schema_fields_and_stable_order():
    target = canonical_target(record()["structured_data"])
    assert list(target) == [
        "notice_type", "title", "reference_no", "issue_date", "target_audience",
        "important_dates", "fees", "action_required", "required_documents",
        "key_points", "issued_by", "summary",
    ]
    assert "field_added_later" not in target


def test_make_example_contains_prompt_completion_and_json_target():
    example = make_example(record())
    assert "NOTICE_TEXT:" in example["prompt"]
    assert example["text"] == example["prompt"] + example["completion"]
    assert example["completion"].endswith("<|endoftext|>")
    target = json.loads(example["completion"].removesuffix("\n<|endoftext|>"))
    assert target["fees"]["amount"] == "500"


def test_invalid_records_are_rejected_without_fabricating_labels():
    bad = record()
    bad["structured_data"] = dict(bad["structured_data"], summary=None)
    with pytest.raises(InvalidNotice, match="summary"):
        make_example(bad)


def test_split_is_stable_and_export_writes_disjoint_files(tmp_path):
    records = [record(f"notice-{index}") for index in range(20)]
    train_path = tmp_path / "train.jsonl"
    valid_path = tmp_path / "validation.jsonl"
    stats = export_records(records, train_path, valid_path, validation_fraction=0.2)

    train_ids = {json.loads(line)["notice_id"] for line in train_path.read_text().splitlines()}
    valid_ids = {json.loads(line)["notice_id"] for line in valid_path.read_text().splitlines()}
    assert train_ids.isdisjoint(valid_ids)
    assert train_ids | valid_ids == {item["notice_id"] for item in records}
    assert stats["train"] == len(train_ids)
    assert stats["validation"] == len(valid_ids)
    assert split_name("notice-1", 0.2) == split_name("notice-1", 0.2)


def test_chunk_examples_use_aligned_chunk_labels():
    long_text = "First paragraph with header.\n\n" + ("Second paragraph with deadline. " * 120)
    chunks = split_notice_text(long_text)
    source = record("long-notice")
    source["raw_text"] = long_text
    source["chunk_extractions"] = [
        dict(source["structured_data"], title=f"Chunk {index}")
        for index in range(len(chunks))
    ]

    examples = make_chunk_examples(source)

    assert len(examples) == len(chunks)
    assert examples[0]["parent_notice_id"] == "long-notice"
    assert examples[0]["chunk_index"] == 1
    assert examples[-1]["chunk_count"] == len(chunks)
    assert all("::chunk-" in item["notice_id"] for item in examples)
