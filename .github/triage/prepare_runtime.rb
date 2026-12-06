# frozen_string_literal: true

require_relative 'state_adapter'
require File.expand_path(ARGV.fetch(0))
ConversationState.prepend(BoxWeaveConversation)
IssueAssessment.prepend(BoxWeaveTargetGuard)
IssueAssessment.prepend(BoxWeaveStateWitness)
assessment = IssueAssessment.new
assessment.run
assessment.boxweave_state_witness if assessment.boxweave_prepare_skipped? && !assessment.failed?
exit(assessment.failed? ? 1 : 0)
