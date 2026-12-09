"""
Atlassian Document Format (ADF) Helper (Spec 02 §8.4.5, §11.3)
==============================================================

Converts plain text into a valid Atlassian Document Format (ADF v1)
JSON structure required by Jira REST API v3.
"""

from typing import Dict, Any, List


def text_to_adf(text: str) -> Dict[str, Any]:
    """
    Convert plain text paragraphs into ADF format v1.
    Each non-empty block of lines separated by double newlines becomes a paragraph.
    Single newlines within paragraphs become hardBreaks.
    """
    if not text:
        text = ""

    paragraphs = text.split("\n\n")
    content_nodes: List[Dict[str, Any]] = []

    for para in paragraphs:
        cleaned_para = para.strip()
        if not cleaned_para:
            continue

        inline_nodes: List[Dict[str, Any]] = []
        lines = cleaned_para.split("\n")
        for i, line in enumerate(lines):
            if line:
                inline_nodes.append({"type": "text", "text": line})
            if i < len(lines) - 1:
                inline_nodes.append({"type": "hardBreak"})

        if inline_nodes:
            content_nodes.append({
                "type": "paragraph",
                "content": inline_nodes
            })

    if not content_nodes:
        # Jira requires at least one paragraph node
        content_nodes = [{
            "type": "paragraph",
            "content": []
        }]

    return {
        "version": 1,
        "type": "doc",
        "content": content_nodes
    }
