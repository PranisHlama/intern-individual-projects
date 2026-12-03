document.addEventListener("DOMContentLoaded", async () => {
    const container = document.getElementById("onlyoffice-editor");
    const backButton = document.getElementById("back-to-odoo");

    if (!container) {
        return;
    }

    let docEditor = null;
    let hasUnsavedChanges = false;
    let auditSent = false;

    // Back to the Odoo page the user came from, reloaded; else the file's
    // form. replace: browser Back won't reopen the editor.
    const goBack = () => {
        const from = document.referrer ? new URL(document.referrer) : null;
        window.location.replace(
            from?.origin === location.origin && from.pathname.startsWith("/odoo")
                ? from.href
                : backButton.dataset.returnUrl
        );
    };

    // Let ONLYOFFICE ask about unsaved changes first; it then calls
    // onRequestClose.
    backButton.addEventListener("click", (event) => {
        event.preventDefault();
        docEditor ? docEditor.requestClose() : goBack();
    });

    try {
        const response = await fetch(container.dataset.configUrl);

        if (!response.ok) {
            throw new Error(`Config request failed: ${response.status}`);
        }

        const config = await response.json();

        if (config.error) {
            throw new Error(config.error);
        }

        if (typeof DocsAPI === "undefined") {
            throw new Error("ONLYOFFICE DocsAPI is not available.");
        }

        // Note in the chatter that the user left with unsaved edits.
        const sendUnsavedAudit = () => {
            if (!hasUnsavedChanges || auditSent) {
                return;
            }

            auditSent = true;
            const payload = JSON.stringify({ event: "unsaved_edit" });
            const blob = new Blob([payload], { type: "application/json" });

            if (!navigator.sendBeacon(config.unsavedAuditUrl, blob)) {
                fetch(config.unsavedAuditUrl, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: payload,
                    keepalive: true,
                }).catch((error) => {
                    console.error("Unsaved audit request failed:", error);
                });
            }
        };

        config.events = {
            onDocumentStateChange: (event) => {
                hasUnsavedChanges = event.data === true;
            },
            onRequestClose: () => {
                sendUnsavedAudit();
                goBack();
            },
        };

        // ONLYOFFICE's own close button.
        config.editorConfig.customization.close = {
            visible: true,
            text: "Close",
        };

        docEditor = new DocsAPI.DocEditor("onlyoffice-editor", config);
    } catch (error) {
        console.error("ONLYOFFICE initialization failed:", error);

        const box = document.createElement("div");
        box.style.cssText = "padding: 30px; font-family: sans-serif;";
        const title = document.createElement("h2");
        title.textContent = "Unable to open document";
        const text = document.createElement("p");
        text.textContent = error.message;
        box.append(title, text);
        container.replaceChildren(box);
    }
});
