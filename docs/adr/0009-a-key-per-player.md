# ADR-0009: Each player signs in with a key of their own, sent as a request header

- **Status:** Accepted by the owner, 2026-12-14 (Proposed the same day)
- **Deciders:** the owner
- **Specs affected:** `mvp-online`

## Context

The endpoint is public on HTTPS: Claude connects to a custom connector from Anthropic's cloud, not from the player's
computer, so an address signed with AWS credentials can't be used. The endpoint must know which player is asking, so
that each gets their own rules, squads and answers, and must refuse everyone else. A player adds the connector
themselves, on any plan (Free allows one connector). The owner chose a key per player on 2026-12-14 (`mvp-online`'s
decision 1).

## Options

| Option | For | Against |
|---|---|---|
| A. A key per player, in the `Authorization` header | Offered to every plan for a connector a player adds; no authorization server; the owner hands out and replaces keys; one middleware and a few SSM parameters | A shared secret: whoever has it can ask as that player until the owner replaces it |
| B. OAuth (Claude's client by CIMD, dynamic registration, or the player's own client), with Amazon Cognito | No shared secret; tokens expire and refresh | An authorization server with RFC 8414 and RFC 9728 metadata, PKCE S256, token rotation, Claude's callback (`https://claude.ai/api/mcp/auth_callback`) to build and test, for two players |
| C. No sign-in, an unguessable address | Nothing to build | The address is the key, sent in every log and history; no way to tell players apart |

## Decision

**A.** Each player gets a random key of 256 bits (`secrets.token_urlsafe(32)`), made by `make key USER=<user>` and
printed once for the owner to hand over. Only its SHA-256 hash is stored, as the SecureString
`/fantadamus/keys/<user>`. The endpoint reads the hashes when it starts and at most every five minutes after, hashes
the presented key, and compares with `hmac.compare_digest`. A match answers as that player; anything else gets 401
and runs no tool. No key or hash is logged. The player types `Authorization` = `Bearer <key>` under the connector's
request headers when adding it.

## Consequences

- The owner replaces or withdraws a key with `make key`, effective within five minutes, without a deploy.
- A connector's sign-in can't be edited once added: a new key means removing the connector and adding it again.
- **Move to OAuth (option B)** when the players are more than a few, or a key is known to have been passed around;
  that is a new ADR, with Cognito as the candidate.

## Sources

- Anthropic, [Authentication for connectors](https://claude.com/docs/connectors/building/authentication): the
  options, the request headers, and what OAuth requires of the server.
- Anthropic, [Remote MCP custom connectors](https://claude.com/docs/connectors/custom/remote-mcp): connections from
  Anthropic's cloud; up to four request headers; `Authorization` allowed.
- Anthropic Help Center, [Custom connectors using remote MCP](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp):
  the plans, and Free's one connector.
