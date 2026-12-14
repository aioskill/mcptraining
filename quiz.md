# MCP course quiz

Choose one answer per question. Each question is worth one point. Questions 1–10 test
course theory; questions 11–15 test lab outcomes. The answer key identifies the
supporting slides or lab. See the [lab overview](labs/README.md) for exercise links.

## Theory · 10 questions

1. What best describes generative AI as presented in the course?
   - A. A system that guarantees every generated statement is correct
   - B. A model that uses learned patterns, a prompt, and context to generate content
   - C. A database engine that executes every SQL query in a prompt
   - D. A system limited to sorting existing records

2. What makes an AI workflow agentic?
   - A. It produces one answer without using results from later steps.
   - B. It invokes every available tool before answering.
   - C. It chooses actions toward a goal and adapts to the results.
   - D. It must run several models in separate containers.

3. Which sequence represents the ReAct loop?
   - A. Reason about the next step, act, observe the result, then decide whether to continue.
   - B. Observe the final answer, then call a tool to justify it.
   - C. Act once, ignore the tool result, and return the original plan.
   - D. Send every user message directly to a database.

4. Which statement correctly describes MCP host, client, and server responsibilities?
   - A. The host runs SQL, the client stores all application data, and the server displays UI.
   - B. The server chooses the user's model, while the host only forwards raw TCP packets.
   - C. The client authorizes database records, while the server only renders prompts.
   - D. The host mediates user and model interactions, the client manages an MCP connection,
     and the server exposes capabilities and enforces its policies.

5. How does a JSON-RPC notification differ from a request that expects a response?
   - A. It always contains an `id` and receives a `result`.
   - B. It has no request `id`, so the receiver does not send a matching response.
   - C. It can only be sent over HTTP.
   - D. It bypasses MCP initialization.

6. Which mapping of MCP primitives is correct?
   - A. Tool: reusable message template; resource: operation; prompt: URI-based data
   - B. Tool: URI-based data; resource: message template; prompt: operation
   - C. Tool: operation; resource: URI-based context; prompt: reusable message template
   - D. Tool: authentication token; resource: model; prompt: transport

7. What must happen before an MCP client lists or calls a server's tools?
   - A. The server must approve a database write.
   - B. The client must download every resource body.
   - C. The client and server must complete initialization and capability negotiation.
   - D. The client must start an OAuth browser flow, even for a local stdio server.

8. Which transport choice matches the deployment patterns taught in the course?
   - A. `stdio` for a shared remote endpoint and Streamable HTTP for a local child process
   - B. HTTPS for local subprocess messages and browser redirects for remote MCP calls
   - C. Either transport is required to expose the same TCP port to every user.
   - D. `stdio` for a locally launched server and Streamable HTTP for a network service

9. In an authorization-code flow with S256 PKCE, what does the client send?
   - A. The challenge in the authorization request, then the original verifier with the code
     at the token endpoint
   - B. The original verifier in the authorization request, then the challenge with the code
     at the token endpoint
   - C. The access token as the verifier before the user signs in
   - D. The challenge only to the MCP server after receiving an access token

10. Which design makes a human approval safe for a sensitive write?
    - A. A client-supplied `approved=true` flag that works for any later change
    - B. An approval bound to the actor, engagement, record, target status, and expected
      revision, with an expiry and single use
    - C. A permanent approval for every writer who has read scope
    - D. A review note that the server never checks when applying the write

## Lab outcomes · 5 questions

11. In Lab 3, the client trusts the lab CA, but HTTPS to `127.0.0.1` fails because the
    certificate has only `DNS:localhost` as a subject alternative name. Which check failed?
    - A. Certificate expiration
    - B. Certificate chain trust
    - C. Token audience validation
    - D. Certificate name matching

12. In Lab 4, one request uses an expired token to call a read tool. Another uses a valid
    token with only `inventory.read` to call the update tool. What HTTP statuses result?
    - A. `403`, then `401`
    - B. `403`, then `403`
    - C. `401`, then `401`
    - D. `401`, then `403`

13. In Lab 5, `reader-a` belongs to `ENG-A` and looks up the `ENG-B` application
    `APP-200`. How does the protected MCP tool respond?
    - A. It returns the record because the token has read scope.
    - B. It returns HTTP `200` with an MCP tool error marked `isError` whose text
      contains `NOT_ACCESSIBLE`.
    - C. It returns HTTP `401` and asks the user to sign in again.
    - D. It returns the other engagement's record after a confirmation prompt.

14. In Lab 6, the model proposes an `UPDATE` instead of a SELECT. Which controls
    independently prevent the write?
    - A. The table list and the 25-row result cap
    - B. The MCP server's SELECT-only policy and the MySQL account's SELECT-only grants
    - C. The model instructions and the HTTPS certificate
    - D. The Docker health check and the database schema description

15. In Lab 7, the inventory worker cannot find `APP-999`. What should the coordinator do?
    - A. Call the assessment worker with an empty record.
    - B. Stop before assessment and report that inventory failed.
    - C. Ask the assessment worker to query the MCP server directly.
    - D. Return the last assessment for a different application.

<details>
<summary>Answer key and explanations</summary>

1. **B** — A generative model creates content from learned patterns and the supplied prompt
   and context; its output still needs checking. *Slide 5.*
2. **C** — An agent selects actions toward a goal and uses results to decide what to do next.
   Multiple containers are not required. *Slide 6.*
3. **A** — ReAct cycles through reasoning, action, and observation. The observation informs
   the next decision. *Slide 7.*
4. **D** — The host mediates the interaction, its MCP client connects and calls capabilities,
   and the server publishes contracts and enforces policy. *Slides 10–11.*
5. **B** — Notifications have no request ID and do not receive a matching response.
   Requests use IDs to match responses. *Slide 12.*
6. **C** — Tools perform operations, resources provide context by URI, and prompts provide
   reusable message templates. *Slides 18–21.*
7. **C** — Initialization negotiates the protocol version and capabilities before discovery
   and tool calls. *Slide 13.*
8. **D** — A stdio client launches a local child process; a remote or shared server can
   expose Streamable HTTP. *Slides 15 and 37.*
9. **A** — The client keeps the verifier and sends its S256 challenge during authorization.
   It supplies the verifier with the code during token exchange. *Slides 43–44.*
10. **B** — Binding approval to the exact change, expiry, and one use limits stale,
    substituted, and replayed writes. *Slides 53 and 56.*
11. **D** — The trusted CA establishes the chain, but the requested IP does not match the
    certificate's `localhost` DNS name. *Lab 3.*
12. **D** — The expired credential produces `401`; a valid token without write scope
    produces `403`. *Lab 4.*
13. **B** — The token passes authentication and read-scope checks, then the tool enforces
    engagement isolation. The approver has a separate pending-review exception. *Lab 5.*
14. **B** — The MCP server rejects the statement before execution, and MySQL separately
    denies writes by the reader account. *Lab 6.*
15. **B** — Without inventory evidence, the coordinator stops before it calls assessment.
    *Lab 7.*

</details>
