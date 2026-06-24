import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, AutoModelForSequenceClassification
from bert_score import BERTScorer
import numpy as np
import json
import gc
from typing import List, Any, Tuple
import pandas as pd # Needed for handling input data as a DataFrame if from CSV

# Import settings
from config.settings import (
    system_prompt, query_prompt, generation_model_name, evaluation_model_name,
    generation_configs, evaluation_configs, model_final_tag, model_final_tag_end,
    model_output_start, model_output_end, basic, intermediate, advanced, readability_levels,
    logger
)

# Global models and tokenizers (loaded once)
generation_model = None
generation_tokenizer = None
nli_model = None
nli_tokenizer = None
bert_scorer = None


def load_nlp_models():
    global generation_model, generation_tokenizer, nli_model, nli_tokenizer, bert_scorer
    if generation_model is None:
        logger.info(f"Loading generation model: {generation_model_name}")
        generation_model = AutoModelForCausalLM.from_pretrained(generation_model_name, device_map="auto")
        generation_tokenizer = AutoTokenizer.from_pretrained(generation_model_name)
        logger.info("Generation model loaded.")

    if nli_model is None:
        logger.info(f"Loading NLI model: {evaluation_model_name}")
        nli_model = AutoModelForSequenceClassification.from_pretrained(evaluation_model_name, device_map="auto")
        nli_tokenizer = AutoTokenizer.from_pretrained(evaluation_model_name)
        logger.info("NLI model loaded.")

    if bert_scorer is None:
        logger.info("Loading BERT Scorer (bert-base-uncased)")
        bert_scorer = BERTScorer(model_type="bert-base-uncased", device="cuda" if torch.cuda.is_available() else "cpu")
        logger.info("BERT Scorer loaded.")


# Functions for generation
def generate(model: AutoModelForCausalLM, tokenizer: AutoTokenizer, query: str, hyperparameters: dict, sp: str = None) -> Tuple[str, Any, str]:
    messages = []
    if sp is not None:
        messages.append({
            "role": "system",
            "content": sp
        })
    messages.append({
        "role": "user",
        "content": query
    })

    input_text = tokenizer.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True
    )
    input_tokens = tokenizer.apply_chat_template(
        messages,
        tokenize=True,
        add_generation_prompt=True,
        return_tensors="pt"
    ).to(model.device)

    with torch.no_grad():
        output = model.generate(input_ids=input_tokens,
                                return_dict_in_generate=True,
                                output_scores=False,
                                **hyperparameters)
    return output, input_tokens, input_text


def process_raw_output(o, i, model_final_tag, model_final_tag_end, model_output_start, model_output_end):
    output_no_input = generation_tokenizer.decode(o.sequences[0][len(i[0]):])
    try:
        output_no_thinking = output_no_input[output_no_input.index(model_final_tag) + len(model_final_tag):output_no_input.index(model_final_tag_end)]
        output_no_spaces = output_no_thinking.replace("\n", "")
        output_only_json = output_no_spaces[output_no_spaces.index(model_output_start) + len(model_output_start):output_no_spaces.rindex(model_output_end)]
        return json.loads(output_only_json)
    except Exception as e:
        logger.warning(f"Failed to parse standard output, trying fallback: {e}")
        try: # Fallback for models that might not include the full tag structure
            # Attempt to find JSON directly
            start_idx = output_no_input.find(model_output_start)
            end_idx = output_no_input.rfind(model_output_end)
            if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
                json_string = output_no_input[start_idx + len(model_output_start):end_idx].strip()
                return json.loads(json_string)
            else:
                raise ValueError("Could not find JSON block in fallback parsing.")
        except Exception as fallback_e:
            logger.error(f"Error with processing output, even with fallback: {fallback_e}")
            raise ValueError(f"Failed to extract JSON from model output: {output_no_input}") from fallback_e


def process_patient_data(
    clinical_note: str,
    diagnoses: List[str],
    medications: List[str],
    readability_level_key: str
) -> Tuple[dict, dict, list]:
    """
    Processes a single patient's data to generate a personalized discharge summary.

    Args:
        clinical_note: The full discharge clinical note as a string.
        diagnoses: A list of diagnosis strings.
        medications: A list of medication strings.
        readability_level_key: 'basic', 'intermediate', or 'advanced'.

    Returns:
        A tuple containing:
            - A dictionary of keywords and their explanations for UI tooltips.
            - A list of actionable items.
            - The full generated discharge summary JSON object.
    """
    load_nlp_models() # Ensure models are loaded

    readability_level_text = readability_levels.get(readability_level_key, basic)

    # Format inputs for the model
    diagnoses_str = "\n".join([f"- {d}" for d in diagnoses])
    medications_str = "\n".join([f"- {m}" for m in medications])

    example_query = query_prompt.format(
        readability_level_text, clinical_note, diagnoses_str, medications_str
    )

    logger.info(f"Generating summary for readability level: {readability_level_key}")
    o, i, _ = generate(generation_model, generation_tokenizer, example_query, generation_configs, sp=system_prompt)

    generated_output = process_raw_output(o, i, model_final_tag, model_final_tag_end, model_output_start, model_output_end)
    logger.debug(f"Generated output: {json.dumps(generated_output, indent=2)}")

    # Prepare data for UI (finalized_output.json and final_actions.json equivalents)
    keywords_for_ui = {}
    actionable_items_for_ui = []

    # Process medications for keywords
    keep = ["regimen", "purpose"]
    for med_dict in generated_output.get("medication_list", []):
        med_name = med_dict.get("med_name")
        if med_name:
            keywords_for_ui[med_name] = {
                "basic": "\n".join([v for k, v in med_dict.items() if k in keep]), # Using current level as 'basic' for simplicity
                "intermediate": "\n".join([v for k, v in med_dict.items() if k in keep]), # Placeholder for now
                "advanced": "\n".join([v for k, v in med_dict.items() if k in keep])      # Placeholder for now
            }

    # Process diagnoses for keywords
    for diag_dict in generated_output.get("diagnosis_list", []):
        original_diag = diag_dict.get("original")
        new_diag = diag_dict.get("new")
        if original_diag:
            keywords_for_ui[original_diag] = {
                "basic": new_diag,
                "intermediate": new_diag, # Placeholder for now
                "advanced": new_diag      # Placeholder for now
            }
            # Also consider the 'new' diagnosis as a keyword if it's significantly different
            if new_diag and new_diag != original_diag:
                 keywords_for_ui[new_diag] = {
                    "basic": new_diag,
                    "intermediate": new_diag,
                    "advanced": new_diag
                }


    # Process actionable items
    for item in generated_output.get("follow_up_instructions", []):
        actionable_items_for_ui.append(f"{item.get('action', 'N/A')} - {item.get('timeframe', 'N/A')}")

    # Add warning signs as actionable items as well if desired for the UI display
    for warning in generated_output.get("warning_signs", []):
         actionable_items_for_ui.append(f"Warning Sign: {warning}")


    # Clean up memory
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    gc.collect()

    return keywords_for_ui, actionable_items_for_ui, generated_output
