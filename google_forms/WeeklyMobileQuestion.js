/**
 * ============================================================
 * KrishiMitra AI
 * WeeklyMobileQuestion.js
 *
 * One-off change to the LIVE Weekly form: adds the required
 * "mobile number" question (field mobile_number, defined in
 * definitions/WeeklyQuestions.js) right after "Farmer Name".
 *
 * The backend ingest matches weekly responses to farmers by this
 * number; farmers can't know their Farmer ID.
 *
 * Usage (Apps Script editor): run addWeeklyMobileQuestion().
 * Safe to re-run: it does nothing if the question already exists.
 * Only the newest Weekly form (the one being shared) is changed.
 * ============================================================
 */

function addWeeklyMobileQuestion() {

  const form = newestFormOfKind_(findKrishiMitraForms(), "weekly");
  if (!form) {
    Logger.log("No Weekly form found. Nothing changed.");
    return;
  }

  const question = weeklyQuestion_("mobile_number");
  const after = weeklyQuestion_("farmer_name");

  const items = form.getItems();
  const titles = items.map(function (item) { return item.getTitle(); });

  if (titles.indexOf(question.title) !== -1) {
    Logger.log("Mobile number question already present. Nothing changed.");
    return;
  }

  const afterIndex = titles.indexOf(after.title);
  if (afterIndex === -1) {
    Logger.log("'%s' not found in the Weekly form. Nothing changed.", after.title);
    return;
  }

  const item = form.addTextItem()
    .setTitle(question.title)
    .setRequired(true)
    .setValidation(mobileNumberValidation());

  form.moveItem(item.getIndex(), afterIndex + 1);

  const responses = form.getResponses().length;
  Logger.log("Added the mobile number question after '%s'.", after.title);
  Logger.log("Responses so far: %s%s", responses,
    responses ? " (these have no mobile number; ingest falls back to the typed Farmer ID)" : "");
  Logger.log("Form: %s", form.getEditUrl());

}


function weeklyQuestion_(field) {

  const matches = WEEKLY_QUESTIONS.filter(function (q) { return q.field === field; });
  if (matches.length !== 1) {
    throw new Error("WEEKLY_QUESTIONS has no single question with field " + field);
  }
  return matches[0];

}
