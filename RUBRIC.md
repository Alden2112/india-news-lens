# How to label a headline

Each item names one **government** and one **headline**. Judge only the words of the
headline, as an ordinary reader who sees nothing else. Do not guess the outlet, do not
use what you know about the event, and do not judge whether the headline is true or fair.

**Question: after reading this headline alone, does that government look better, worse, or neither?**

| Label | Use it when |
|---|---|
| `favourable` | The headline makes the government look good: praise, success, strength, or its own positive claims passed on without challenge. |
| `critical` | The headline makes the government look bad: failure, blame, harm, suspicion, or critics' attacks on it passed on. |
| `neutral` | A plain report of what happened, both sides given equal weight, or nothing about how the government performed. |

Rules for hard cases:

1. **Bad news is not automatically critical.** "Mine blast toll rises to 33" is neutral. "Mine accidents rose as inspections dropped" is critical.
2. **Good news is not automatically favourable.** "India, EU sign trade deal" is neutral. "Historic win as India seals mother of all deals" is favourable.
3. **Quoting a side counts.** "Opposition slams PM over deal" is critical, because the attack is what the reader takes away. "BJP hits back at Rahul's lies on deal" is favourable.
4. **An action against an opponent or critic** (raid, arrest, case) is neutral unless the wording makes the government look strong or abusive.
5. **Other governments don't count.** Judge only the government named in the item. If the headline is about a different government or party, choose `neutral`.
6. **Elections and party politics are neutral.** Election results, party wins and losses, alliances, candidate lists and party campaign events (rallies, manifestos, defections) are `neutral` unless the wording praises or attacks the government's performance. "BJP-SAD alliance wins 18 wards, setback for AAP" is neutral, and so is "PM hails BJP's civic poll win". "Voters punish Centre over price rise" is critical.
7. **A party is not the government.** The governing party (for the central government, the BJP) counts as the government only when the headline is about what the government did: a policy, law, decision, scheme or its record. "BJP leader's remark sparks row" is neutral. "Opposition slams BJP government's farm law" is critical.
8. **Governors and Lieutenant Governors** are not the central government. Their actions count as the central government's only when the headline frames them as the Centre's, for example "Centre's L-G blocks Delhi bill". Otherwise choose `neutral`.
9. If torn between neutral and a side, choose `neutral`.

`voice` (model labellers only) says where the slant comes from: `outlet` if it is in the
headline's own wording rather than a quote, `quoted` if it comes from a person or party being
reported, `none` for neutral headlines.
