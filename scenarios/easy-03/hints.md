## Hint 1
The response body of the failing request already contains the gateway's complaint. Run the
`curl` from step 1 again and read the `detail` field word by word. The same text is in the
log: `lab errors`.

## Hint 2
The gateway answers 404 and says the model `chat-small-2` does not exist.
`curl -s localhost:8001/v1/models` lists the chat models it does have. Now search the service
for where that name comes from: `grep -rn "chat-small" workspace/assist/`.

## Hint 3
`workspace/assist/config.py` sets `chat_model: str = "chat-small-2"`, a model the gateway
does not serve. Release 1.5.0 changed it from `chat-small-1`. Set it back to
`"chat-small-1"`, then `lab ship`.
