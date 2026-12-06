# frozen_string_literal: true

# Exact two prompt changes accepted by lab runs 47605785618 and 47605967573.
path = 'lib/triage.agent.md'
text = File.read(path)
marker = 'Finish by calling submit_decision with its structured arguments.'
abort 'upstream finish instruction changed' unless text.scan(marker).length == 1
text = text.sub(marker, marker + "\nAfter submit_decision succeeds, finish the CLI session with the single word Done. Do not make further tool calls or write public comment text in the final CLI response. This is a transport acknowledgement, not a public reply, and does not replace the structured decision.")
text += "\nFor an issue about functionality or a reported defect, if inspected release notes or documented change history establish that a relevant fix shipped or a feature has not yet shipped in the reporter's version, provide that useful version-specific answer in the structured decision. Do not equate a release with the default branch; stay silent if evidence is insufficient or a participant requested the bot stop. Preserve the existing evidence, citation and publication rules.\n"
File.write(path, text)

path = 'lib/issue.agent.md'
text = File.read(path)
old = 'read with read_evidence as release:<tag>.'
abort 'expected upstream reference mismatch changed' unless text.scan(old).length == 1
text = text.sub(old, 'read with read_evidence using the exact release:<numeric ID> reference returned by list_releases or search_changes; never substitute a version tag for the ID.')
text += "\nFor a bug report that states a version, before asking for missing diagnostics, check recent release notes with list_releases or search_changes using a distinctive symptom. Read the matching stable release record using its returned reference. If it explicitly fixes the reported problem and is newer than the reporter\u0027s version, cite it and recommend updating. If no matching evidence exists, continue normal triage. Do not run this check for a stop request, thanks, or another follow-up that needs no response. For changes not yet released, tell the reporter plainly which version does not have the feature, rather than giving instructions that cannot work in that version.\n"
File.write(path, text)
