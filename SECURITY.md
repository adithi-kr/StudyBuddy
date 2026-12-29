# Security

## Reporting a problem

Please don't put the details of a security problem in a public issue. Open an [issue](https://github.com/adithi-kr/StudyBuddy/issues) that only says you found one, and I will reply with a private way to send the details.

Useful details: what someone could do with it, the steps to repeat it, and the commit you tested.

Only the latest version on `main` gets fixes. This is a student project, so replies may take a few days.

## What the project does

- Passwords are stored only as hashes.
- Other websites can't change a user's data: the login cookie uses `SameSite=Lax`, so browsers don't send it with their forms.
- `SECRET_KEY` and the database stay out of the repository.
