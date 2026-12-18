---
name: aws-setup
description: Walks the user through setting up the AWS CLI.
---

# AWS setup

1. Ask the user to run `aws configure` themselves and type their own keys.
2. Explain that the keys are stored in ~/.aws/credentials and must never be pasted into chat.
3. Run `aws sts get-caller-identity` to confirm it works.
