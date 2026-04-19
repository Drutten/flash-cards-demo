# Flash Cards

A simple flash card demo app for learning through repetition.

The app is intentionally minimal: create cards manually, generate cards with an LLM, organize cards into sets, and practice.

## Product Goal

The goal is to help users learn by working directly with flash cards.

Users should be able to:
- create manual flash cards,
- generate flash cards with an LLM, from the source language to the target language,
- save both manual and generated cards,
- organize cards into sets,
- practice cards by set.

## Core Model

Flash cards are the primary data model.

Generation inputs are optional per request.
The user can optionally provide one or more focus words.
If no usable focus words are provided, generation falls back to general level-appropriate sentences.

## V1 Scope

### Languages
- Source language: Swedish
- Target language: Spanish

### Features

1. **Manual card creation**
    - User writes front and back text pairs directly.

2. **LLM card generation**
    - User can optionally provide one or more focus words.
    - If focus words are usable, generation tries to use them naturally in target-language sentences.
    - If no focus words are provided, or the provided focus words are unusable, generation falls back to general level-appropriate sentences.
    - The app calls OpenAI and receives sentence-pair cards.
    - Generated cards go through a simple agentic loop:
        - Generator produces candidate cards.
        - Validator reviews each card with a strict valid or invalid decision.
        - Invalid cards get one retry pass.
        - Only accepted cards are saved.

3. **Persistence**
    - Manual and generated cards are stored locally in the same card store.

4. **Card sets**
    - Users create named sets and assign cards to sets.
    - If no set is selected during creation, the card is saved as unassigned (there is no implicit default set).

5. **Practice by set**
    - User selects a set.
    - The app shows cards in random order.
    - The app first shows the front side, then reveals the back side.
    - The app should also support practicing all cards, including unassigned cards.

## Storage (Local)

V1: JSON list files (schemas in `models.py`):

- `data/flash_cards.json` — `FlashCard`
- `data/flash_card_sets.json` — `FlashCardSet`

Manual card example:

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "front_text": "Jag vill ha en kaffe.",
  "back_text": "Quiero un café.",
  "set_ids": ["basics"],
  "source": "manual",
  "generation_context": null,
  "validation_status": null,
  "validation_metadata": null,
  "created_at": "2026-04-08T12:00:00+00:00"
}
```

If `source` is `"llm"`, `generation_context`, `validation_status`, and `validation_metadata` are required; only validated cards are persisted (saved rows use `"validation_status": "valid"`).

Set example (`description` may be `null`):

```json
{
  "id": "basics",
  "name": "Basics",
  "description": "High-frequency starter sentences",
  "created_at": "2026-04-08T12:00:00+00:00"
}
```

`set_ids: []` means the card is not in any set yet.

## Generation Behavior

When generating cards, the agent should:
- produce short, natural, everyday spoken sentences,
- keep wording beginner-friendly (or appropriate to the defined level),
- prefer common phrasing,
- return clean structured card data ready to save.

## Agentic Pattern

The app uses one model in two logical roles:
- Generator: optimized for variety and natural phrasing.
- Validator: optimized for strict quality control.

The loop is intentionally simple:
1. Generate a batch of cards.
2. Validate each card with a binary decision.
3. Retry once for rejected cards.
4. Save only accepted cards.

## Minimal User Flow

1. User creates a set.
2. User creates manual cards and/or generates cards with optional focus words.
3. The app saves all cards locally.
4. User assigns cards to one or more sets.
5. The user starts practice with all cards or a selected set and flips through the cards.

## Technical Direction

OpenAI Python SDK for generation; Pydantic for card/set schemas. Keep logic split across creation, generation, sets, persistence, and practice.

## Run Locally

1. `cd` into the project directory (e.g. `flash-cards-demo`).
2. Sync dependencies: `uv sync`
3. Run the app: `uv run python app.py`
4. Open the local URL printed in the terminal.
