/**
 * ============================================================
 * KrishiMitra AI
 * CloseForms.js
 *
 * Ends the P0 survey phase: stops the live KrishiMitra forms from
 * accepting new responses. Already-collected responses and the
 * linked Google Sheets are NOT touched — this only flips
 * "Accepting responses" off and shows a bilingual closed message.
 *
 * Forms are found by title prefix in the owner's Drive (form IDs are
 * not stored anywhere because createKrishiMitraForm() makes a new
 * form on every run — so duplicates from re-runs are closed too).
 *
 * Usage (Apps Script editor):
 *   1. listKrishiMitraForms()   — dry run, logs what would be closed
 *   2. closeKrishiMitraForms()  — actually closes them
 *   reopenKrishiMitraForms()    — undo, if needed
 * ============================================================
 */

const KRISHIMITRA_FORM_TITLE_PREFIX = "🌾 KrishiMitra AI |";

const KRISHIMITRA_CLOSED_MESSAGE =
`KrishiMitra AI सर्वेक्षण आता बंद झाले आहे. आपल्या सहभागाबद्दल धन्यवाद!

The KrishiMitra AI survey is now closed. Thank you for taking part!`;


/**
 * Returns every Google Form in Drive whose title starts with the
 * KrishiMitra prefix (skips trashed files).
 */
function findKrishiMitraForms() {

  const forms = [];

  const files = DriveApp.getFilesByType(MimeType.GOOGLE_FORMS);

  while (files.hasNext()) {

    const file = files.next();

    if (file.isTrashed()) continue;

    if (file.getName().indexOf(KRISHIMITRA_FORM_TITLE_PREFIX) !== 0) continue;

    forms.push(FormApp.openById(file.getId()));

  }

  return forms;
}


function logFormStatus_(form) {

  Logger.log(
    "%s | accepting=%s | responses=%s | %s",
    form.getTitle(),
    form.isAcceptingResponses(),
    form.getResponses().length,
    form.getEditUrl()
  );

}


/** Dry run — logs the forms that closeKrishiMitraForms() would close. */
function listKrishiMitraForms() {

  const forms = findKrishiMitraForms();

  Logger.log("Found %s KrishiMitra form(s):", forms.length);

  forms.forEach(logFormStatus_);

}


/** Stops all KrishiMitra forms from accepting new responses. */
function closeKrishiMitraForms() {

  const forms = findKrishiMitraForms();

  forms.forEach(function (form) {

    form
      .setCustomClosedFormMessage(KRISHIMITRA_CLOSED_MESSAGE)
      .setAcceptingResponses(false);

    logFormStatus_(form);

  });

  Logger.log("Closed %s form(s).", forms.length);

}


/** Undo: re-opens all KrishiMitra forms. */
function reopenKrishiMitraForms() {

  const forms = findKrishiMitraForms();

  forms.forEach(function (form) {

    form.setAcceptingResponses(true);

    logFormStatus_(form);

  });

  Logger.log("Re-opened %s form(s).", forms.length);

}
