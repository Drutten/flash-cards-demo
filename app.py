from __future__ import annotations

from collections import Counter
import random
from typing import TypedDict
from uuid import uuid4

import gradio as gr
from dotenv import load_dotenv

from generation import generate_cards, validate_generated_cards
from models import FlashCard, FlashCardSet, GenerationContext, LanguagePair
from storage import ensure_data_files, load_card_sets, load_cards, save_card_sets, save_cards

load_dotenv(override=True)

ALL_CARDS_OPTION = "All cards"
DEFAULT_LANGUAGE_PAIR = LanguagePair()


class PracticeCardState(TypedDict):
    id: str | None
    front_text: str
    back_text: str


def sorted_card_sets() -> list[FlashCardSet]:
    return sorted(load_card_sets(), key=lambda card_set: card_set.name.casefold())


def set_choices() -> list[str]:
    return [card_set.name for card_set in sorted_card_sets()]


def practice_set_choices() -> list[str]:
    return [ALL_CARDS_OPTION, *set_choices()]


def set_name_to_id_map() -> dict[str, str]:
    return {card_set.name: card_set.id for card_set in load_card_sets()}


def set_id_to_name_map() -> dict[str, str]:
    return {card_set.id: card_set.name for card_set in load_card_sets()}


def resolve_set_ids(selected_set_names: list[str] | None) -> list[str]:
    name_to_id = set_name_to_id_map()
    return [name_to_id[name] for name in (selected_set_names or []) if name in name_to_id]


def format_set_names(set_ids: list[str]) -> str:
    if not set_ids:
        return "Unassigned"

    id_to_name = set_id_to_name_map()
    set_names = [id_to_name[set_id] for set_id in set_ids if set_id in id_to_name]
    return ", ".join(set_names) if set_names else "Unassigned"


def format_generation_summary(card: FlashCard) -> str:
    if card.source == "manual":
        return "Manual"

    pair = card.generation_context.language_pair
    proficiency_level = card.generation_context.proficiency_level
    locale_label = f"/{pair.target_locale}" if pair.target_locale else ""
    pair_label = f"{pair.source_code}->{pair.target_code}{locale_label}"

    if card.generation_context.focus_words:
        return f"{pair_label} | {proficiency_level} | Focus words: {', '.join(card.generation_context.focus_words)}"

    return f"{pair_label} | {proficiency_level} | General"


def card_sets_table() -> list[list[str]]:
    return [
        [card_set.name, card_set.description or "", card_set.created_at]
        for card_set in sorted_card_sets()
    ]


def cards_table() -> list[list[str]]:
    cards = load_cards()
    return [
        [
            card.front_text,
            card.back_text,
            format_set_names(card.set_ids),
            card.source,
            format_generation_summary(card),
        ]
        for card in cards
    ]


def focus_words_table(focus_words: list[str]) -> list[list[str]]:
    return [[word] for word in focus_words]


def set_checkbox_update(selected_values: list[str] | None = None):
    return gr.update(choices=set_choices(), value=selected_values or [])


def practice_dropdown_update(selected_value: str | None = None):
    value = selected_value if selected_value in practice_set_choices() else ALL_CARDS_OPTION
    return gr.update(choices=practice_set_choices(), value=value)


def focus_word_dropdown_update(focus_words: list[str], selected_value: str | None = None):
    value = selected_value if selected_value in focus_words else None
    return gr.update(choices=focus_words, value=value)


def card_option_label(card: FlashCard) -> str:
    front_preview = " ".join(card.front_text.split())[:36]
    back_preview = " ".join(card.back_text.split())[:36]
    return f"{front_preview} -> {back_preview} [{card.id[:8]}]"


def card_label_to_id_map() -> dict[str, str]:
    return {card_option_label(card): card.id for card in load_cards()}


def card_dropdown_update(selected_value: str | None = None):
    choices = list(card_label_to_id_map().keys())
    value = selected_value if selected_value in choices else None
    return gr.update(choices=choices, value=value)


def delete_button_update(is_confirming: bool):
    return gr.update(value="Confirm delete" if is_confirming else "Delete card")


def load_card_for_management(selected_card_label: str | None):
    if not selected_card_label:
        return (
            "Choose a card to edit or delete.",
            "",
            "",
            set_checkbox_update(),
            None,
            delete_button_update(is_confirming=False),
        )

    card_id = card_label_to_id_map().get(selected_card_label)
    if not card_id:
        return (
            "Selected card was not found. Refresh and try again.",
            "",
            "",
            set_checkbox_update(),
            None,
            delete_button_update(is_confirming=False),
        )

    card = next((item for item in load_cards() if item.id == card_id), None)
    if card is None:
        return (
            "Selected card was not found. Refresh and try again.",
            "",
            "",
            set_checkbox_update(),
            None,
            delete_button_update(is_confirming=False),
        )

    selected_set_names = [name for name in format_set_names(card.set_ids).split(", ") if name != "Unassigned"]
    return (
        f"Loaded card: {card.id[:8]}",
        card.front_text,
        card.back_text,
        set_checkbox_update(selected_set_names),
        None,
        delete_button_update(is_confirming=False),
    )


def update_existing_card(
    selected_card_label: str | None,
    front_text: str,
    back_text: str,
    selected_set_names: list[str],
):
    clean_front_text = front_text.strip()
    clean_back_text = back_text.strip()
    rows = cards_table()

    if not selected_card_label:
        return (
            "Select a card to update.",
            gr.update(value=rows),
            gr.update(value=rows),
            card_dropdown_update(),
            front_text,
            back_text,
            set_checkbox_update(selected_set_names),
            None,
            delete_button_update(is_confirming=False),
        )

    if not clean_front_text or not clean_back_text:
        return (
            "Both card sides are required.",
            gr.update(value=rows),
            gr.update(value=rows),
            card_dropdown_update(selected_card_label),
            front_text,
            back_text,
            set_checkbox_update(selected_set_names),
            None,
            delete_button_update(is_confirming=False),
        )

    card_id = card_label_to_id_map().get(selected_card_label)
    if not card_id:
        return (
            "Selected card was not found. Refresh and try again.",
            gr.update(value=rows),
            gr.update(value=rows),
            card_dropdown_update(),
            "",
            "",
            set_checkbox_update(),
            None,
            delete_button_update(is_confirming=False),
        )

    cards = load_cards()
    card = next((item for item in cards if item.id == card_id), None)
    if card is None:
        return (
            "Selected card was not found. Refresh and try again.",
            gr.update(value=rows),
            gr.update(value=rows),
            card_dropdown_update(),
            "",
            "",
            set_checkbox_update(),
            None,
            delete_button_update(is_confirming=False),
        )

    card.front_text = clean_front_text
    card.back_text = clean_back_text
    card.set_ids = resolve_set_ids(selected_set_names)
    save_cards(cards)

    updated_rows = cards_table()
    updated_label = card_option_label(card)
    return (
        "Card updated.",
        gr.update(value=updated_rows),
        gr.update(value=updated_rows),
        card_dropdown_update(updated_label),
        card.front_text,
        card.back_text,
        set_checkbox_update(selected_set_names),
        None,
        delete_button_update(is_confirming=False),
    )


def delete_existing_card(selected_card_label: str | None, pending_delete_card_label: str | None):
    rows = cards_table()
    if not selected_card_label:
        return (
            "Select a card to delete.",
            gr.update(value=rows),
            gr.update(value=rows),
            card_dropdown_update(),
            "",
            "",
            set_checkbox_update(),
            None,
            delete_button_update(is_confirming=False),
        )

    if pending_delete_card_label != selected_card_label:
        return (
            "Click 'Confirm delete' to permanently delete this card.",
            gr.update(value=rows),
            gr.update(value=rows),
            card_dropdown_update(selected_card_label),
            gr.update(),
            gr.update(),
            gr.update(),
            selected_card_label,
            delete_button_update(is_confirming=True),
        )

    card_id = card_label_to_id_map().get(selected_card_label)
    if not card_id:
        return (
            "Selected card was not found. Refresh and try again.",
            gr.update(value=rows),
            gr.update(value=rows),
            card_dropdown_update(),
            "",
            "",
            set_checkbox_update(),
            None,
            delete_button_update(is_confirming=False),
        )

    cards = load_cards()
    updated_cards = [card for card in cards if card.id != card_id]
    if len(updated_cards) == len(cards):
        return (
            "Selected card was not found. Refresh and try again.",
            gr.update(value=rows),
            gr.update(value=rows),
            card_dropdown_update(),
            "",
            "",
            set_checkbox_update(),
            None,
            delete_button_update(is_confirming=False),
        )

    save_cards(updated_cards)
    updated_rows = cards_table()
    return (
        "Card deleted.",
        gr.update(value=updated_rows),
        gr.update(value=updated_rows),
        card_dropdown_update(),
        "",
        "",
        set_checkbox_update(),
        None,
        delete_button_update(is_confirming=False),
    )


def refresh_ui_data_on_load():
    rows = cards_table()
    return (
        card_sets_table(),
        gr.update(value=rows),
        gr.update(value=rows),
        set_checkbox_update(),
        set_checkbox_update(),
        practice_dropdown_update(),
        card_dropdown_update(),
    )


def add_card_set(name: str, description: str):
    clean_name = name.strip()
    clean_description = description.strip()
    if not clean_name:
        return (
            "Enter a set name before saving.",
            card_sets_table(),
            set_checkbox_update(),
            set_checkbox_update(),
            set_checkbox_update(),
            practice_dropdown_update(),
            name,
            description,
        )

    card_sets = load_card_sets()
    existing_names = {card_set.name.casefold() for card_set in card_sets}
    if clean_name.casefold() in existing_names:
        return (
            f"A set named '{clean_name}' already exists.",
            card_sets_table(),
            set_checkbox_update(),
            set_checkbox_update(),
            set_checkbox_update(),
            practice_dropdown_update(),
            name,
            description,
        )

    card_sets.append(
        FlashCardSet(
            id=str(uuid4()),
            name=clean_name,
            description=clean_description or None,
        )
    )
    card_sets.sort(key=lambda card_set: card_set.name.casefold())
    save_card_sets(card_sets)

    return (
        f"Saved set: {clean_name}",
        card_sets_table(),
        set_checkbox_update(),
        set_checkbox_update(),
        set_checkbox_update(),
        practice_dropdown_update(),
        "",
        "",
    )


def add_manual_card(front_text: str, back_text: str, selected_set_names: list[str]):
    clean_front_text = front_text.strip()
    clean_back_text = back_text.strip()
    if not clean_front_text or not clean_back_text:
        current_rows = cards_table()
        return (
            "Both card sides are required.",
            gr.update(value=current_rows),
            gr.update(value=current_rows),
            card_dropdown_update(),
            front_text,
            back_text,
            set_checkbox_update(selected_set_names),
        )

    card = FlashCard(
        front_text=clean_front_text,
        back_text=clean_back_text,
        set_ids=resolve_set_ids(selected_set_names),
    )
    cards = load_cards()
    cards.append(card)
    save_cards(cards)
    updated_rows = cards_table()

    return (
        "Saved manual flash card.",
        gr.update(value=updated_rows),
        gr.update(value=updated_rows),
        card_dropdown_update(card_option_label(card)),
        "",
        "",
        set_checkbox_update(),
    )


def add_focus_word(new_word: str, focus_words: list[str] | None):
    current_focus_words = list(focus_words or [])
    clean_word = new_word.strip()
    if not clean_word:
        return (
            "Enter a focus word before adding it.",
            current_focus_words,
            focus_words_table(current_focus_words),
            focus_word_dropdown_update(current_focus_words),
            new_word,
        )

    if clean_word.casefold() in {word.casefold() for word in current_focus_words}:
        return (
            f"'{clean_word}' is already in the focus-word list.",
            current_focus_words,
            focus_words_table(current_focus_words),
            focus_word_dropdown_update(current_focus_words),
            "",
        )

    updated_focus_words = [*current_focus_words, clean_word]
    return (
        f"Added focus word: {clean_word}",
        updated_focus_words,
        focus_words_table(updated_focus_words),
        focus_word_dropdown_update(updated_focus_words),
        "",
    )


def remove_focus_word(selected_word: str | None, focus_words: list[str] | None):
    current_focus_words = list(focus_words or [])
    if not selected_word:
        return (
            "Choose a focus word to remove.",
            current_focus_words,
            focus_words_table(current_focus_words),
            focus_word_dropdown_update(current_focus_words),
        )

    updated_focus_words = [word for word in current_focus_words if word != selected_word]
    return (
        f"Removed focus word: {selected_word}",
        updated_focus_words,
        focus_words_table(updated_focus_words),
        focus_word_dropdown_update(updated_focus_words),
    )


def generation_context_label(generation_context: GenerationContext) -> str:
    if generation_context.focus_words:
        return f"focus words: {', '.join(generation_context.focus_words)}"
    return "general level-appropriate sentences"


def accepted_generated_cards_with_metadata(generated_cards, validation_metadata):
    accepted = []
    for generated_card, metadata in zip(generated_cards, validation_metadata):
        if metadata.result.is_valid:
            accepted.append((generated_card, metadata))
    return accepted


def deduplicate_generated_entries(generated_entries):
    deduplicated_entries = []
    seen_pairs = set()
    for generated_card, metadata in generated_entries:
        key = (generated_card.front_text.casefold(), generated_card.back_text.casefold())
        if key in seen_pairs:
            continue
        seen_pairs.add(key)
        deduplicated_entries.append((generated_card, metadata))
    return deduplicated_entries


def summarize_rejection_reasons(reasons: list[str]) -> str:
    if not reasons:
        return ""

    counts = Counter(reasons)
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    summary = ", ".join(f"{reason}: {count}" for reason, count in ordered)
    return f" Rejection reasons: {summary}."


def add_generated_cards(
    focus_words: list[str],
    count: int,
    selected_set_names: list[str],
):
    clean_focus_words = list(focus_words or [])
    current_rows = cards_table()
    generation_context = GenerationContext(focus_words=clean_focus_words)
    requested_count = int(count)

    try:
        generated = generate_cards(
            context=generation_context,
            count=requested_count,
        )
    except Exception as exc:
        current_rows = cards_table()
        return (
            f"Generation failed: {type(exc).__name__}: {exc}",
            gr.update(value=current_rows),
            gr.update(value=current_rows),
            card_dropdown_update(),
            clean_focus_words,
            set_checkbox_update(selected_set_names),
        )

    if not generated:
        current_rows = cards_table()
        return (
            "No valid cards were generated. Try again with a different input.",
            gr.update(value=current_rows),
            gr.update(value=current_rows),
            card_dropdown_update(),
            clean_focus_words,
            set_checkbox_update(selected_set_names),
        )

    _, validation_metadata = validate_generated_cards(
        generated,
        generation_context,
        attempt=0,
    )
    rejection_reasons = [
        metadata.result.reason or "unspecified"
        for metadata in validation_metadata
        if not metadata.result.is_valid
    ]
    accepted_entries = accepted_generated_cards_with_metadata(generated, validation_metadata)
    first_pass_generated_count = len(generated)
    first_pass_accepted_count = len(accepted_entries)
    first_pass_rejected_count = first_pass_generated_count - first_pass_accepted_count

    retry_generated_count = 0
    retry_accepted_count = 0
    if first_pass_rejected_count > 0:
        retry_target = min(first_pass_rejected_count, requested_count - first_pass_accepted_count)
        if retry_target > 0:
            try:
                regenerated = generate_cards(
                    context=generation_context,
                    count=retry_target,
                )
            except Exception:
                regenerated = []

            retry_generated_count = len(regenerated)
            if regenerated:
                _, retry_validation_metadata = validate_generated_cards(
                    regenerated,
                    generation_context,
                    attempt=1,
                )
                retry_entries = accepted_generated_cards_with_metadata(
                    regenerated,
                    retry_validation_metadata,
                )
                rejection_reasons.extend(
                    [
                        metadata.result.reason or "unspecified"
                        for metadata in retry_validation_metadata
                        if not metadata.result.is_valid
                    ]
                )
                retry_accepted_count = len(retry_entries)
                accepted_entries.extend(retry_entries)

    accepted_entries = deduplicate_generated_entries(accepted_entries)

    if not accepted_entries:
        current_rows = cards_table()
        return (
            "Generated cards were rejected by the validator. Try again with a different input.",
            gr.update(value=current_rows),
            gr.update(value=current_rows),
            card_dropdown_update(),
            clean_focus_words,
            set_checkbox_update(selected_set_names),
        )

    set_ids = resolve_set_ids(selected_set_names)
    cards = load_cards()
    for generated_card, metadata in accepted_entries:
        cards.append(
            FlashCard(
                front_text=generated_card.front_text,
                back_text=generated_card.back_text,
                set_ids=set_ids,
                source="llm",
                generation_context=generation_context,
                validation_status="valid",
                validation_metadata=metadata,
            )
        )
    save_cards(cards)
    updated_rows = cards_table()
    final_saved_count = len(accepted_entries)
    context_label = generation_context_label(generation_context)
    rejection_reason_summary = summarize_rejection_reasons(rejection_reasons)

    return (
        (
            f"Generated {first_pass_generated_count} cards, accepted {first_pass_accepted_count}, "
            f"rejected {first_pass_rejected_count}, regenerated {retry_generated_count}, "
            f"accepted after retry {retry_accepted_count}, saved {final_saved_count} for {context_label}."
            f"{rejection_reason_summary}"
        ),
        gr.update(value=updated_rows),
        gr.update(value=updated_rows),
        card_dropdown_update(),
        clean_focus_words,
        set_checkbox_update(selected_set_names),
    )


def add_generated_cards_with_feedback(
    focus_words: list[str],
    count: int,
    selected_set_names: list[str],
):
    current_rows = cards_table()
    yield (
        "Generating cards... this can take a few seconds.",
        gr.update(value=current_rows),
        gr.update(value=current_rows),
        card_dropdown_update(),
        focus_words,
        set_checkbox_update(selected_set_names),
    )
    yield add_generated_cards(focus_words, count, selected_set_names)


def filtered_cards(selected_scope: str | None) -> list[FlashCard]:
    cards = load_cards()
    if not selected_scope or selected_scope == ALL_CARDS_OPTION:
        return cards

    set_id = set_name_to_id_map().get(selected_scope)
    if not set_id:
        return cards

    return [card for card in cards if set_id in card.set_ids]


def next_random_card(selected_scope: str | None) -> tuple[PracticeCardState, str, str, str]:
    cards = filtered_cards(selected_scope)
    if not cards:
        empty_state: PracticeCardState = {
            "id": None,
            "front_text": "",
            "back_text": "",
        }
        scope_label = selected_scope or ALL_CARDS_OPTION
        return (
            empty_state,
            f"No flash cards available for {scope_label.lower()}.",
            "",
            "",
        )

    card = random.choice(cards)
    card_state: PracticeCardState = {
        "id": str(card.id),
        "front_text": card.front_text,
        "back_text": card.back_text,
    }
    status = f"Card source: {card.source} | Sets: {format_set_names(card.set_ids)}"
    return (
        card_state,
        card.front_text,
        "",
        status,
    )


def show_answer(card_state: PracticeCardState | None) -> str:
    if not card_state or not card_state.get("id"):
        return "Pick a card first."
    return card_state["back_text"]


def build_app() -> gr.Blocks:
    ensure_data_files()

    with gr.Blocks(title="Flash Cards") as demo:
        initial_state: PracticeCardState = {
            "id": None,
            "front_text": "",
            "back_text": "",
        }
        current_card = gr.State(initial_state)
        generation_focus_words_state = gr.State([])

        gr.Markdown(
            "# Flash Cards\n"
            f"Simple local-first flash cards with sets, manual authoring, and {DEFAULT_LANGUAGE_PAIR.source_name} to {DEFAULT_LANGUAGE_PAIR.target_name} LLM generation."
        )

        with gr.Tab("Sets"):
            set_status = gr.Markdown()
            set_name = gr.Textbox(label="Set name", placeholder="Travel")
            set_description = gr.Textbox(
                label="Description",
                placeholder="Useful phrases for trains, hotels, and restaurants",
            )
            save_set_button = gr.Button("Save set", variant="primary")
            sets_grid = gr.Dataframe(
                headers=["Name", "Description", "Created at"],
                value=card_sets_table(),
                interactive=False,
                row_count=(0, "dynamic"),
                col_count=(3, "fixed"),
            )

        with gr.Tab("Manual Cards"):
            card_status = gr.Markdown()
            front_text = gr.Textbox(
                label="Front",
                placeholder="Jag vill ha en kaffe.",
            )
            back_text = gr.Textbox(
                label="Back",
                placeholder="Quiero un café.",
            )
            manual_set_selector = gr.CheckboxGroup(
                label="Assign to sets",
                choices=set_choices(),
                value=[],
            )
            save_card_button = gr.Button("Save manual card", variant="primary")
            cards_grid = gr.Dataframe(
                headers=["Front", "Back", "Sets", "Source", "Generation"],
                value=cards_table(),
                interactive=False,
                row_count=(0, "dynamic"),
                col_count=(5, "fixed"),
            )

        with gr.Tab("Generate"):
            generation_status = gr.Markdown(
                (
                    f"Generate {DEFAULT_LANGUAGE_PAIR.source_name} to {DEFAULT_LANGUAGE_PAIR.target_name} cards. "
                    f"Focus words are optional, but if you use them they should be in {DEFAULT_LANGUAGE_PAIR.target_name}. "
                    "If no usable focus words are provided, the app falls back to general level-appropriate sentences."
                )
            )
            focus_words_status = gr.Markdown()
            with gr.Row():
                generation_focus_word_input = gr.Textbox(
                    label=f"Focus word ({DEFAULT_LANGUAGE_PAIR.target_name}, optional)",
                    placeholder="café",
                    info=(
                        f"Enter optional focus words in {DEFAULT_LANGUAGE_PAIR.target_name}. "
                        "If none are usable, generation falls back to general sentences."
                    ),
                    scale=4,
                )
                add_focus_word_button = gr.Button("Add word", scale=1)
            focus_words_grid = gr.Dataframe(
                headers=["Focus words"],
                value=focus_words_table([]),
                interactive=False,
                row_count=(0, "dynamic"),
                col_count=(1, "fixed"),
            )
            with gr.Row():
                remove_focus_word_dropdown = gr.Dropdown(
                    label="Remove word",
                    choices=[],
                    value=None,
                    scale=4,
                )
                remove_focus_word_button = gr.Button("Remove word", scale=1)
            generation_set_selector = gr.CheckboxGroup(
                label="Assign generated cards to sets",
                choices=set_choices(),
                value=[],
            )
            generation_count = gr.Slider(
                minimum=1,
                maximum=20,
                value=8,
                step=1,
                label="Number of cards",
            )
            generate_button = gr.Button("Generate cards", variant="primary")
            generation_cards_grid = gr.Dataframe(
                headers=["Front", "Back", "Sets", "Source", "Generation"],
                value=cards_table(),
                interactive=False,
                row_count=(0, "dynamic"),
                col_count=(5, "fixed"),
            )

        with gr.Tab("Manage Cards"):
            manage_status = gr.Markdown("Choose a card, then update or delete it.")
            pending_delete_card_label = gr.State(None)
            manage_card_dropdown = gr.Dropdown(
                label="Select card",
                choices=list(card_label_to_id_map().keys()),
                value=None,
            )
            manage_front_text = gr.Textbox(label="Front")
            manage_back_text = gr.Textbox(label="Back")
            manage_set_selector = gr.CheckboxGroup(
                label="Assign to sets",
                choices=set_choices(),
                value=[],
            )
            with gr.Row():
                update_card_button = gr.Button("Update card", variant="primary")
                delete_card_button = gr.Button("Delete card", variant="stop")

        with gr.Tab("Practice"):
            practice_status = gr.Markdown("Practice all cards or filter by set.")
            practice_set_dropdown = gr.Dropdown(
                label="Practice scope",
                choices=practice_set_choices(),
                value=ALL_CARDS_OPTION,
            )
            prompt_text = gr.Textbox(label="Front", interactive=False)
            answer_text = gr.Textbox(label="Back", interactive=False)
            with gr.Row():
                next_card_button = gr.Button("Next random card", variant="primary")
                show_answer_button = gr.Button("Show answer")

        save_set_button.click(
            fn=add_card_set,
            inputs=[set_name, set_description],
            outputs=[
                set_status,
                sets_grid,
                manual_set_selector,
                generation_set_selector,
                manage_set_selector,
                practice_set_dropdown,
                set_name,
                set_description,
            ],
        )

        save_card_button.click(
            fn=add_manual_card,
            inputs=[front_text, back_text, manual_set_selector],
            outputs=[
                card_status,
                cards_grid,
                generation_cards_grid,
                manage_card_dropdown,
                front_text,
                back_text,
                manual_set_selector,
            ],
        )

        add_focus_word_button.click(
            fn=add_focus_word,
            inputs=[generation_focus_word_input, generation_focus_words_state],
            outputs=[
                focus_words_status,
                generation_focus_words_state,
                focus_words_grid,
                remove_focus_word_dropdown,
                generation_focus_word_input,
            ],
            queue=False,
            show_progress="hidden",
        )

        remove_focus_word_button.click(
            fn=remove_focus_word,
            inputs=[remove_focus_word_dropdown, generation_focus_words_state],
            outputs=[
                focus_words_status,
                generation_focus_words_state,
                focus_words_grid,
                remove_focus_word_dropdown,
            ],
            queue=False,
            show_progress="hidden",
        )

        generate_button.click(
            fn=add_generated_cards_with_feedback,
            inputs=[
                generation_focus_words_state,
                generation_count,
                generation_set_selector,
            ],
            outputs=[
                generation_status,
                cards_grid,
                generation_cards_grid,
                manage_card_dropdown,
                generation_focus_words_state,
                generation_set_selector,
            ],
            show_progress="full",
        )

        manage_card_dropdown.change(
            fn=load_card_for_management,
            inputs=[manage_card_dropdown],
            outputs=[
                manage_status,
                manage_front_text,
                manage_back_text,
                manage_set_selector,
                pending_delete_card_label,
                delete_card_button,
            ],
            queue=False,
            show_progress="hidden",
        )

        update_card_button.click(
            fn=update_existing_card,
            inputs=[manage_card_dropdown, manage_front_text, manage_back_text, manage_set_selector],
            outputs=[
                manage_status,
                cards_grid,
                generation_cards_grid,
                manage_card_dropdown,
                manage_front_text,
                manage_back_text,
                manage_set_selector,
                pending_delete_card_label,
                delete_card_button,
            ],
        )

        delete_card_button.click(
            fn=delete_existing_card,
            inputs=[manage_card_dropdown, pending_delete_card_label],
            outputs=[
                manage_status,
                cards_grid,
                generation_cards_grid,
                manage_card_dropdown,
                manage_front_text,
                manage_back_text,
                manage_set_selector,
                pending_delete_card_label,
                delete_card_button,
            ],
        )

        next_card_button.click(
            fn=next_random_card,
            inputs=[practice_set_dropdown],
            outputs=[current_card, prompt_text, answer_text, practice_status],
        )

        show_answer_button.click(
            fn=show_answer,
            inputs=[current_card],
            outputs=[answer_text],
        )

        demo.load(
            fn=refresh_ui_data_on_load,
            outputs=[
                sets_grid,
                cards_grid,
                generation_cards_grid,
                manual_set_selector,
                generation_set_selector,
                practice_set_dropdown,
                manage_card_dropdown,
            ],
            queue=False,
            show_progress="hidden",
        )

    return demo


if __name__ == "__main__":
    build_app().queue().launch()
    