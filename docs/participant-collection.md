# Collect the required human sessions

The current dataset has no consented human sessions. The recorded requirement is at least 50. Do not use automation to fill this gap.

## Prepare

1. Recruit volunteers. Ten people with five tasks each is one possible plan.
2. Explain that the app uses fictional balances, payees, and payments. It records page visits, click times, and key counts. It does not record entered key text.
3. Obtain written consent before collection. Participation is voluntary. A participant can stop before the operator saves the session.
4. Store consent documents outside the repository. Use an opaque participant reference and consent reference in the app. Do not enter names, real account numbers, passwords, or contact details.
5. Run `make collection-api`. Open [Research Lab](http://127.0.0.1:8001/#lab).

## Complete each task

1. In Research Lab, create a human task with the participant reference, consent reference, and a new task index. Attest written consent only after it exists.
2. Give the displayed task and local task link to the participant. The link works on the computer running the app.
3. Let the participant operate the interface manually. They must use the assigned fictional payee and amount.
4. Ask the participant to select **Review payment**. No real transfer occurs.
5. Check that the task is complete. Finish it from Research Lab only after you verify that a consenting person performed it. Keep mismatches as failures for review.
6. Repeat with a new task index. Keep the same participant reference for the same person.

## Freeze and evaluate

Keep every session from one participant in one partition. Reserve different participants for train, calibration, selection, and test. A single participant cannot establish performance on unseen people.

After collection, add the dedicated human collection to a new release. Do not modify an earlier frozen release. Verify at least 50 accepted manual sessions and at least 1,000 observed sessions in total. Train and select with development roles only. Then open the new locked test. Report actual class counts, missing classes, failures, and all mandatory metrics.

The automated requirement audit must remain incomplete until these records exist and the new evaluation includes consented human test sessions.
