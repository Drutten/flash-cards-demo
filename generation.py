from __future__ import annotations

import json

from dotenv import load_dotenv
from openai import OpenAI
from pydantic import BaseModel, ValidationError

from models import GenerationContext, CardValidationResult, CardValidationMetadata

load_dotenv(override=True)

MODEL_NAME = "gpt-4o-mini"


class GeneratedCard(BaseModel):
    front_text: str
    back_text: str


def _build_messages(context: GenerationContext, count: int) -> list[dict[str, str]]:
    pair = context.language_pair
    source_language_name = pair.source_name
    target_language_name = pair.target_name
    target_locale = pair.target_locale
    proficiency_level = context.proficiency_level
    locale_instruction = (
        f"Use natural spoken {target_language_name} as used in {target_locale}."
        if target_locale
        else f"Use natural spoken {target_language_name}; prefer colloquial expressions over formal language."
    )

    system_prompt = (
        f"You generate {source_language_name} to {target_language_name} flash cards for beginners. "
        "Return JSON only."
    )

    prompt_context = (
        f"Focus {target_language_name} words: {', '.join(context.focus_words)}"
        if context.focus_words
        else "No focus words were provided. Generate general everyday sentences appropriate to the selected level."
    )

    user_prompt = f"""
Generate {count} {source_language_name} -> {target_language_name} flash cards.

{prompt_context}

Requirements:
- Target proficiency level: {proficiency_level}.
- Adjust vocabulary and grammar to this level.
- {locale_instruction}
- Keep sentences short and simple.
- {source_language_name} sentence max 12 words.
- {target_language_name} sentence max 12 words.
- One meaning per card.
- Avoid duplicates.
- No markdown.

Core rules:
- The source sentence must be written in natural {source_language_name} only.
- The target sentence must be written in natural {target_language_name} only.
- Do not use {target_language_name} words inside the {source_language_name} sentence.
- Do not use {source_language_name} words inside the {target_language_name} sentence.
- The source and target sentences must express the same meaning.
- Both sentences must be natural and correct in their own language (not word-for-word if unnatural).
- If usable focus words are provided, try to use them naturally in the target sentence.
- If no usable focus words are provided, fall back to general level-appropriate sentences.

Focus word rules (only apply if focus words are provided):
- Focus words are expected to be {target_language_name} vocabulary.
- If a focus word is not {target_language_name} or cannot be used naturally and correctly in {target_language_name}, ignore it.
- Each target sentence must include at least one focus word when possible.
- Focus words must not appear in the source sentence.
- Try to cover as many focus words as possible across all cards, but prioritize natural and simple sentences over coverage.
- The same focus word may appear in multiple or all cards.
- When focus words are words that can change form (e.g., verbs or adjectives), use natural forms:
  - vary verb forms across cards instead of always using the base form
  - ensure adjectives match the noun naturally (e.g., gender and number)

Return ONLY valid JSON with this exact shape:
{{
  "cards": [
    {{
        "front_text": "Source sentence",
        "back_text": "Target sentence"
    }}
  ]
}}
""".strip()
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def generate_cards(
    *,
    context: GenerationContext,
    count: int,
) -> list[GeneratedCard]:
    if count < 1 or count > 30:
        raise ValueError("Count must be between 1 and 30.")

    client = OpenAI()
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=_build_messages(context, count),
        response_format={"type": "json_object"},
        temperature=0.5,
    )

    content = response.choices[0].message.content or "{}"
    data = json.loads(content)
    cards_data = data.get("cards", [])
    if not isinstance(cards_data, list):
        raise ValueError("Invalid LLM response format: 'cards' must be a list.")

    parsed: list[GeneratedCard] = []
    seen_pairs: set[tuple[str, str]] = set()
    for item in cards_data:
        try:
            card = GeneratedCard.model_validate(item)
        except ValidationError:
            continue

        front_text = card.front_text.strip()
        back_text = card.back_text.strip()
        if not front_text or not back_text:
            continue

        key = (front_text.casefold(), back_text.casefold())
        if key in seen_pairs:
            continue

        seen_pairs.add(key)
        parsed.append(GeneratedCard(front_text=front_text, back_text=back_text))

    return parsed[:count]


def _build_validator_messages(
    cards: list[GeneratedCard],
    context: GenerationContext,
) -> list[dict[str, str]]:
    """Build strict validator prompt for deterministic binary decisions."""
    pair = context.language_pair
    source_language_name = pair.source_name
    target_language_name = pair.target_name
    focus_words_str = (
        f"Focus words: {', '.join(context.focus_words)}"
        if context.focus_words
        else "No focus words were provided."
    )

    cards_str = "\n".join(
        f"{i + 1}. {card.front_text} | {card.back_text}" for i, card in enumerate(cards)
    )

    system_prompt = (
        f"You are a strict quality reviewer for {source_language_name}->{target_language_name} flash cards. "
        "Validate each card. Return JSON only. Be harsh and precise."
    )

    user_prompt = f"""Validate these {len(cards)} flash cards:

{cards_str}

Context:
- Source language: {source_language_name}
- Target language: {target_language_name}
- Proficiency level: {context.proficiency_level}
- {focus_words_str}

Validation rules (all must pass):
1. Front text (source): Max 12 words. Must be in {source_language_name}. Not empty.
2. Back text (target): Max 12 words. Must be in {target_language_name}. Not empty.
3. Semantic equivalence: Both sides express the same meaning.
4. Natural language: Both sides are natural and grammatically correct.
5. Language purity: Each sentence must be in the correct language. Accept shared or loan words if they are natural in that language.
6. Focus word coverage (if applicable):
  - If valid focus words exist, at least one must appear in the back text when it can be used naturally.
  - If no focus words are valid or usable, ignore this rule.

Return ONLY valid JSON:
{{
  "validations": [
    {{
      "index": 0,
      "is_valid": true,
      "reason": null
    }},
    {{
      "index": 1,
      "is_valid": false,
      "reason": "exceeds_length"
    }}
  ]
}}

Use concise reason codes: exceeds_length, language_mix, empty_field, invalid_grammar, focus_word_missing, meaning_mismatch, unnatural.
Return exactly {len(cards)} validations, one per card, indexed 0-{len(cards) - 1}.
""".strip()

    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


class _CardValidationResult(BaseModel):
    """Validator response shape."""

    index: int
    is_valid: bool
    reason: str | None = None


def _accept_all_with_reason(
    cards: list[GeneratedCard],
    *,
    attempt: int,
    reason: str,
) -> tuple[list[GeneratedCard], list[CardValidationMetadata]]:
    validation_metadata_list = []
    for _card in cards:
        validation_metadata_list.append(
            CardValidationMetadata(
                validator_model=MODEL_NAME,
                attempt=attempt,
                result=CardValidationResult(is_valid=True, reason=reason),
            )
        )
    return cards, validation_metadata_list


def _parse_validation_results(
    cards: list[GeneratedCard],
    validations_data: object,
    *,
    attempt: int,
) -> tuple[list[GeneratedCard], list[CardValidationMetadata]]:
    if not isinstance(validations_data, list):
        return _accept_all_with_reason(cards, attempt=attempt, reason="validator_output_invalid")

    parsed_validations: dict[int, _CardValidationResult] = {}
    for item in validations_data:
        try:
            validation = _CardValidationResult.model_validate(item)
        except ValidationError:
            continue

        if validation.index < 0 or validation.index >= len(cards):
            continue
        if validation.index in parsed_validations:
            continue

        parsed_validations[validation.index] = validation

    if len(parsed_validations) != len(cards):
        return _accept_all_with_reason(cards, attempt=attempt, reason="validator_output_incomplete")

    accepted_cards: list[GeneratedCard] = []
    validation_metadata_list: list[CardValidationMetadata] = []
    for index, card in enumerate(cards):
        validation = parsed_validations[index]
        metadata = CardValidationMetadata(
            validator_model=MODEL_NAME,
            attempt=attempt,
            result=CardValidationResult(is_valid=validation.is_valid, reason=validation.reason),
        )
        validation_metadata_list.append(metadata)
        if validation.is_valid:
            accepted_cards.append(card)

    return accepted_cards, validation_metadata_list


def validate_generated_cards(
    cards: list[GeneratedCard],
    context: GenerationContext,
    *,
    attempt: int = 0,
) -> tuple[list[GeneratedCard], list[CardValidationMetadata]]:
    """
    Validate generated cards using strict validator role.

    Args:
        cards: List of generated cards to validate.
        context: Generation context (language pair, proficiency, focus words).

    Returns:
        Tuple of (accepted_cards, validation_metadata_list).
        On validator error, returns all cards accepted with error reason in metadata.
    """
    if not cards:
        return cards, []

    try:
        client = OpenAI()
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=_build_validator_messages(cards, context),
            response_format={"type": "json_object"},
            temperature=0.0,  # Deterministic
        )
        content = response.choices[0].message.content or "{}"
        data = json.loads(content)
        validations_data = data.get("validations", [])
    except Exception as exc:
        return _accept_all_with_reason(
            cards,
            attempt=attempt,
            reason=f"validator_error: {type(exc).__name__}",
        )

    return _parse_validation_results(cards, validations_data, attempt=attempt)
