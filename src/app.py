from flask import Flask, render_template, request, jsonify
import os
import json
from werkzeug.utils import secure_filename

# Import NLP service and settings
from backend.nlp_service import process_patient_data, load_nlp_models
from config.settings import logger

app = Flask(__name__, static_folder='frontend', template_folder='frontend')

# Ensure models are loaded when the app starts
with app.app_context():
    load_nlp_models()
    logger.info("NLP models pre-loaded at application startup.")

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/upload_and_process', methods=['POST'])
def upload_and_process():
    if 'dischargeNote' not in request.files or \
       'medications' not in request.files or \
       'diagnoses' not in request.files:
        return jsonify({"error": "Missing one or more required files."}), 400

    discharge_note_file = request.files['dischargeNote']
    medications_file = request.files['medications']
    diagnoses_file = request.files['diagnoses']
    readability_level = request.form.get('readabilityLevel', 'intermediate')

    if discharge_note_file.filename == '' or \
       medications_file.filename == '' or \
       diagnoses_file.filename == '':
        return jsonify({"error": "No selected file for one or more inputs."}), 400

    try:
        discharge_note_content = discharge_note_file.read().decode('utf-8')
        medications_content = [line.strip() for line in medications_file.read().decode('utf-8').splitlines() if line.strip()]
        diagnoses_content = [line.strip() for line in diagnoses_file.read().decode('utf-8').splitlines() if line.strip()]

        logger.info(f"Processing request for readability level: {readability_level}")
        logger.debug(f"Discharge note (first 100 chars): {discharge_note_content[:100]}...")
        logger.debug(f"Medications: {medications_content}")
        logger.debug(f"Diagnoses: {diagnoses_content}")

        keywords, actionable_items, full_summary = process_patient_data(
            clinical_note=discharge_note_content,
            diagnoses=diagnoses_content,
            medications=medications_content,
            readability_level_key=readability_level
        )

        # The full_summary contains 'diagnosis_list', 'medication_list', 'follow_up_instructions', 'warning_signs'
        # We need to map it to the structure expected by the UI for discharge instructions
        ui_summary_data = {
            "Diagnoses": full_summary.get("diagnosis_list", []),
            "Medications": full_summary.get("medication_list", []),
            "Discharge Instructions": full_summary.get("follow_up_instructions", []), # Adjust if `follow_up_instructions` is used for `instructions-text`
            "ActionableItems": full_summary.get("follow_up_instructions", []) + full_summary.get("warning_signs", []) # Combine if needed for action items
        }

        # For the instructions-text, we'll combine follow_up_instructions into a single string
        # and also include warning signs if they are to be displayed there.
        combined_instructions_text = ""
        if full_summary.get("follow_up_instructions"):
            combined_instructions_text += "<h3>Follow-up Instructions:</h3><ul>"
            for item in full_summary["follow_up_instructions"]:
                combined_instructions_text += f"<li>{item.get('action', '')} - {item.get('timeframe', '')}</li>"
            combined_instructions_text += "</ul>"
        if full_summary.get("warning_signs"):
            if combined_instructions_text:
                combined_instructions_text += "<br>"
            combined_instructions_text += "<h3>Warning Signs:</h3><ul>"
            for sign in full_summary["warning_signs"]:
                combined_instructions_text += f"<li>{sign}</li>"
            combined_instructions_text += "</ul>"
        if not combined_instructions_text:
            combined_instructions_text = "No specific discharge instructions or warning signs provided."

        response_data = {
            "keywords": keywords,
            "actionable_items": actionable_items,
            "summary": { # This structure directly maps to how the JS populates the UI
                "diagnosis_list": full_summary.get("diagnosis_list", []),
                "medication_list": full_summary.get("medication_list", []),
                "discharge_instructions": combined_instructions_text, # This will populate the instructions-text p tag
            }
        }

        return jsonify(response_data), 200

    except Exception as e:
        logger.error(f"Error during processing: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    # Flask runs on 127.0.0.1:5000 by default
    app.run(debug=True)