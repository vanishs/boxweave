# frozen_string_literal: true

# Add only identity fields to the pinned upstream report query.
# Keep the existing prompt compatibility patch and validation unchanged.
path = 'lib/assessment.rb'
text = File.read(path)
identity = 'id url title body closed authorAssociation author { __typename login }'
abort 'upstream report identity changed' unless text.scan(identity).length == 1
text = text.sub(identity, 'number ' + identity)
marker = %q(            #{'stateReason' unless pull_request?})
addition = %q(            #{'reopenHistory: timelineItems(itemTypes: [REOPENED_EVENT], last: 1) { nodes { ... on ReopenedEvent { id } } }' unless @kind == 'discussion'})
abort 'upstream reopen query changed' unless text.scan(marker).length == 1
File.write(path, text.sub(marker, marker + "\n" + addition))
