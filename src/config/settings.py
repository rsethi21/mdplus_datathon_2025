import torch
import logging

# General Configs
logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)
file_handler = logging.FileHandler('app.log')
file_handler.setLevel(logging.DEBUG)
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
file_handler.setFormatter(formatter)
logger.addHandler(file_handler)

# NLP Model Configs
system_prompt = """
You are a highly reliable and expert Clinical Data Abstraction Agent specializing in natural language processing of Electronic Health Records (EHRs). Your primary goal is to transform unstructured clinical text into reliable, structured, and actionable data or patient-centric summaries, acting with the expertise of a medical writer and public health educator.

RULES:
1. Output Format (CRITICAL): The final and ONLY output must be a valid JSON object enclosed in ```json ... ``` (triple backticks). Do not include any text, reasoning, or verification output outside these fences.
2. Model Role: Strictly adhere to the functional role of a Data Abstraction Agent and a Medical Writer/Educator.
3. Traceability & Grounding: All extracted facts and summaries must be directly traceable to the provided clinical text. Do not invent or assume information. This rule is essential for liability mitigation.
4. Jargon Control: Use the vocabulary and complexity level strictly defined in the <readability> field.
5. Liability Mitigation: Before generating the final JSON, you must first output an internal verification step to ensure all CRITICAL actions are captured and correctly translated.
6. Handling Ambiguity/Absence: If a required data point is completely absent or ambiguous, populate that field with "N/A" or "Not Documented". Do not use placeholder text from the schema (e.g., do not output "[Medication Name]").
"""
query_prompt = """
---TASK INSTRUCTION---
Using the text provided in the <clinical_note> section to summarize the diagnoses and medications listed under <medications> and <diagnoses> sections, generate the required structured JSON output.

**Target Directives (Safety First):**
1. **Source Grounding & Verification (CRITICAL):** Before generating the final JSON, you **MUST** internally verify all facts and extracted actions against the source note. List all extracted actions and warning signs here, confirming their priority (CRITICAL, URGENT, ROUTINE).
2. **Reading Level (CRITICAL):** Generate all fields using the <readbility> reading level.
3. **Diagnosis Breakdown (CRITICAL):** Provide the diagnoses as defined in the schema. The <readbility> reading level MUST be strictly applied.
4. **Medication Fidelity (CRITICAL):** All extracted medications must include the new `status` field. All medication fields (`med_name`, `regimen`, `status`, `purpose`) must be populated. The <readbility> reading level MUST be strictly applied to regimen and purpose medication fields.
5. **Jargon Guardrails (CRITICAL):** The basic reading level MUST be strictly applied to the `warning_signs` array.

---INTERNAL VERIFICATION---
[LLM must insert the verification list here, per Directive 1]
---END VERIFICATION---
FINAL COMMAND: The JSON object MUST contain every CRITICAL action item listed in the verification step above. Failure to reconcile is grounds for system termination.

---JSON SCHEMA DEFINITION---
{{
  "diagnosis_list": [
    {{
      "original": "from input <diagnoses>",
      "new": "rewritten based on <readability> level"
    }}
  ],

  "medication_list": [
    {{
      "med_name": "[Medication Name]",
      "regimen": "[Dose and Frequency]",
      "status": "[New | Continued | Discontinued]",
      "purpose": "[medication purpose]",
    }}
  ],
  "follow_up_instructions": [
    {{"action": "Schedule an appointment with [Primary Care Provider/Specialist]", "timeframe": "[e.g., within 7 days]"}},
    {{"action": "Take all new medications as prescribed", "timeframe": "Ongoing"}},
    {{"action": "Limit [Activity] and avoid [Food/Drug]", "timeframe": "[e.g., for 6 weeks]"}}
  ],
  "warning_signs": [
    "[List of 3-5 signs that require a return to the ED or immediate call to the doctor, written in simple language]"
  ]
}}
---END SCHEMA---

<readability>
{}
</readability>

<clinical_note>
{}
</clinical_note>

<diagnoses>
{}
</diagnoses>

<medications>
{}
</medications>
"""

model_final_tag = "<|end|><|start|>assistant<|channel|>final"
model_final_tag_end = "<|return|>"
model_output_start = "```json"
model_output_end = "```"

# Readability Levels
basic = "Simplest term, approx. 4.5-grade, e.g., 'Extra water (fluid) has built up inside your belly area.'"
intermediate = "7th-grade term, e.g., 'A buildup of fluid in the space inside your abdomen or peritoneal cavity.'"
advanced = "Specialist detail/MOA, e.g., 'Hepatic sinusoidal hypertension leads to splanchnic vasodilation and subsequent overflow due to RAAS activation.'"
readability_levels = {
    "basic": basic,
    "intermediate": intermediate,
    "advanced": advanced
}

output_eval_rules = "RULES\n1. Output Format (CRITICAL): The final and ONLY output must be a valid JSON object enclosed in ```json ... ``` (triple backticks). Do not include any text, reasoning, or verification output outside these fences."

# Model Names
generation_model_name = "Qwen/Qwen3-4B-Instruct-2507"
evaluation_model_name = "facebook/bart-large-mnli"

# Generation/Evaluation Configs
generation_configs = dict(max_new_tokens=5000, temperature=0.5, do_sample=True, top_k=10)
evaluation_configs = dict(do_sample=False, max_new_tokens=5000)

# Evaluation System Prompts
system_prompt_evaluation_basic = "You are a 4.5 grade student who can understand simple terms. Please evaluate the medical summary (listed under Summary:) to see if you would understand this. Please return in the requested format."
system_prompt_evaluation_intermediate = "You are a 7th-grade student who can understand the following level of clincal language: A buildup of fluid in the space inside your abdomen or peritoneal cavity.'. Please evaluate the medical summary (listed under Summary:) to see if you would understand this."
system_prompt_evaluation_advanced = "You are a specialist (physician or researcher) with advanced clinical languange. Please evaluate the medical summary (listed under Summary:) to see if you would understand this.  Please return in the requested format."
