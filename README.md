<p align="center">
  <img src="frontend/logo.svg" width="96" alt="Logo: a robot head with a spark on top">
</p>

# AI Twin Avatar

**A digital version of Anish Tripathi that recruiters and interviewers can talk to, any time, in the way that suits them.**

Instead of scrolling through a resume, a visitor can simply ask: *"What did you build at your last job?"* or *"Tell me about your projects."* The AI twin answers in plain English, speaks the reply out loud, or shows it as text, using only the facts Anish has provided.

## What a visitor can do

The site offers three ways to chat, and visitors can switch between them at any time without losing the conversation:

- **Avatar:** a friendly animated character speaks each answer, with its mouth moving as it talks.
- **Talk:** the visitor speaks a question and hears the answer read aloud.
- **Type:** a classic text chat.

Long conversations stay easy to follow. The latest question and answer are shown in full, and a History button opens the whole conversation.

## Why it is built this way

- **Honest answers.** The twin answers only from the background, projects and education Anish has shared. If the answer is not there, it says so and points the visitor to contact Anish directly. It is built not to make things up.
- **Respectful of privacy.** Before collecting any details, the twin asks the visitor's permission. Nothing is saved unless the visitor agrees. Visitors are told that the chat is an AI version and that the conversation may be stored.
- **Built to resist misuse.** Attempts to trick the twin into revealing its instructions, or to make it say things Anish would not say, are detected and declined. Each visitor is also rate-limited, so the service stays available for everyone.
- **Easy to keep up to date.** Anish's background lives in a database, not in the website's code. Updates appear in the twin's answers without a new release.

## What makes it useful to a recruiter

- Ask a question in your own words and get a direct answer in seconds.
- Hear the answer spoken aloud while you keep reviewing other candidates.
- Come back later and pick up the same conversation.
- If you would like to get in touch, the twin can share Anish's contact details.

## How it is made

The site is a simple web page. Behind it is a small server that looks up Anish's background, writes the answer with a language model, checks the answer before it is shown, and saves the conversation for review. The language models used are commercial AI services, and a second service takes over automatically if the first is unavailable.

The project is hosted on Vercel, and its knowledge is stored in a Postgres database.

## Status

**Working today:** answers from Anish's background, the three chat modes, the animated avatar, spoken replies, the permission step for sharing details, and the safety checks.

**Planned next:** usage tracking, feedback buttons so visitors can rate answers, a dashboard for reviewing conversations, and a mode that compares a job description with Anish's experience.

## Limitations

- The avatar's mouth movements are a close approximation, not a true lip-sync.
- Talking to the twin works best in Chrome or Edge, because those browsers support voice input.
- The voice that reads answers aloud is whichever voice the visitor's browser provides.
- The twin remembers only the last few exchanges, so very long conversations may lose early context. The full conversation is still kept on screen.

## Tests

Run these from the repository root:

```
pip install -r requirements.txt
python -m pytest backend/tests
node --test tests/js/visit.test.js
```

At the time of writing there are 184 backend tests (pytest) and 13 JavaScript tests, all passing. Counts change as tests are added, so trust the test output over this line.

## License

See [LICENSE](LICENSE).
