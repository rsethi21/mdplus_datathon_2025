document.addEventListener("DOMContentLoaded", () => {
    const uploadForm = document.getElementById("uploadForm");
    const loadingDiv = document.getElementById("loading");
    const errorDiv = document.getElementById("error");
    const summaryOutputDiv = document.getElementById("summary-output");

    const diagList = document.getElementById("diagnoses-list");
    const medList = document.getElementById("medications-list");
    const instructionsText = document.getElementById("instructions-text");
    const actItemsList = document.getElementById("actitems-list");
    const fontSizeSelect = document.getElementById("fontSize");
    const container = document.querySelector('.container');

    let currentKeywords = {}; // Store keywords fetched from the backend

    function highlightKeywords(text) {
        let highlightedText = text;
        for (const key in currentKeywords) {
            const escapedKey = key.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
            const regex = new RegExp(escapedKey, "gi");
            if (highlightedText.match(regex)) { // Only replace if the keyword actually exists in the text
                 highlightedText = highlightedText.replace(regex, (match) => {
                    return `<span class="keyword">${match}
                                <div class="tooltip">
                                    <div style='font-weight:600; margin-bottom:4px;'>Explain:</div>
                                    <button onclick="this.closest('.tooltip').querySelector('p').innerText=currentKeywords['${key}'].basic || ''">Basic</button>
                                    <button onclick="this.closest('.tooltip').querySelector('p').innerText=currentKeywords['${key}'].intermediate || ''">Intermediate</button>
                                    <button onclick="this.closest('.tooltip').querySelector('p').innerText=currentKeywords['${key}'].advanced || ''">Advanced</button>
                                    <p></p>
                                </div>
                            </span>`;
                });
            }
        }
        return highlightedText;
    }

    // Add hover delay to tooltips
    function addTooltipDelay() {
        const tooltips = document.querySelectorAll('.tooltip');
        tooltips.forEach(t => {
            let timeout;
            const parent = t.parentElement;
            parent.addEventListener('mouseenter', () => {
                clearTimeout(timeout);
                t.style.display = 'block';
            });
            parent.addEventListener('mouseleave', () => {
                timeout = setTimeout(() => { t.style.display = 'none'; }, 300);
            });
            t.addEventListener('mouseenter', () => {
                clearTimeout(timeout);
            });
            t.addEventListener('mouseleave', () => {
                timeout = setTimeout(() => { t.style.display = 'none'; }, 300);
            });
        });
    }

    uploadForm.addEventListener("submit", async (event) => {
        event.preventDefault(); // Prevent default form submission

        loadingDiv.style.display = "block";
        errorDiv.style.display = "none";
        summaryOutputDiv.style.display = "none";

        const formData = new FormData(uploadForm);

        try {
            const response = await fetch("/upload_and_process", {
                method: "POST",
                body: formData,
            });

            if (!response.ok) {
                const errorData = await response.json();
                throw new Error(errorData.error || "Something went wrong during processing.");
            }

            const data = await response.json();
            console.log("Received data:", data);

            currentKeywords = data.keywords; // Update global keywords
            const summaryData = data.summary;
            const actionableItems = data.actionable_items;

            // Populate Diagnoses
            diagList.innerHTML = "";
            summaryData.diagnosis_list.forEach(d => {
                const diag = document.createElement("li");
                diag.innerHTML = highlightKeywords(d.new); // Use 'new' diagnosis for display
                diagList.appendChild(diag);
            });

            // Populate Medications
            medList.innerHTML = "";
            summaryData.medication_list.forEach(m => {
                const med = document.createElement("li");
                // Displaying med_name and purpose/regimen from current readability level
                let medDisplay = `${m.med_name}`;
                if (m.regimen) medDisplay += `, Regimen: ${m.regimen}`;
                if (m.purpose) medDisplay += `, Purpose: ${m.purpose}`;

                med.innerHTML = highlightKeywords(medDisplay);
                medList.appendChild(med);
            });

            // Populate Discharge Instructions
            instructionsText.innerHTML = highlightKeywords(summaryData.discharge_instructions || "No specific discharge instructions provided.");

            // Populate Actionable Items
            actItemsList.innerHTML = "";
            actionableItems.forEach(a => {
                const actItem = document.createElement("li");
                actItem.innerHTML = `<label><input type="checkbox"> ${highlightKeywords(a)}</label>`;
                actItemsList.appendChild(actItem);
            });

            // Apply tooltip hover delay after content is rendered
            addTooltipDelay();
            summaryOutputDiv.style.display = "block";

        } catch (error) {
            console.error("Error:", error);
            errorDiv.textContent = `Error: ${error.message}`;
            errorDiv.style.display = "block";
        } finally {
            loadingDiv.style.display = "none";
        }
    });

    // --- Font Size Control ---
    fontSizeSelect.addEventListener("change", function() {
        container.style.fontSize = this.value;
    });
});