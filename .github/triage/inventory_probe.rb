# frozen_string_literal: true

require_relative 'state_adapter'
require File.join(File.expand_path(ARGV.fetch(0)), 'lib', 'assessment')
IssueAssessment.prepend(BoxWeaveTargetGuard)

# Same pinned, identity-extended GraphQL report as the target runtime, no
# state mutation, model, or write permission. Only passed to the local Python
# caller; never printed to Actions logs or uploaded.
class InventoryProbe < IssueAssessment
  def snapshot
    { 'report' => fetch_report }
  end
end

kind, number = ARGV[1, 2]
abort 'invalid inventory target' unless %w[issue pull_request].include?(kind) && number.match?(/\A[1-9]\d{0,9}\z/) && Integer(number) <= 2_147_483_647
environment = ENV.to_h.merge('TRIAGE_KIND' => kind, 'TRIAGE_NUMBER' => number,
                             'TRIAGE_DRY_RUN' => 'true', 'TRIAGE_REVIEWS' => 'off')
puts JSON.generate(InventoryProbe.new(environment).snapshot)
