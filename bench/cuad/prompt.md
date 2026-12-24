Build one entry of a contract register.

1. Read the whole contract in /workspace/contracts/@ID@.txt, from the first line to the last. Use your file reading tool, and keep reading until you reach the end of the file.
2. Write your answers to /workspace/out/@ID@.json.
3. Reply with the single word DONE.

The JSON file must be one object with exactly these ten keys:

- "parties": the parties to the contract
- "agreement_date": the date of the contract
- "expiration_date": when the initial term ends
- "renewal_term": how the contract renews after the initial term
- "renewal_notice": the notice needed to stop a renewal
- "governing_law": the state or country whose law applies
- "termination_for_convenience": whether a party can terminate without cause
- "assignment": limits on transferring the contract to a third party
- "liability_cap": a limit on a party's liability
- "audit_rights": a party's right to audit the other's books, records or premises

Each value must be an object with two keys:

- "answer": a short answer in your own words, or null if the contract does not say
- "quote": the sentence that supports the answer, copied exactly, or null

Work alone. Do not search the web, do not start sub-agents, and do not write a script to find the answers. Do not ask questions.
