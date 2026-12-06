# frozen_string_literal: true

require 'json'
require_relative 'publication'

# Limit retries, not allowance. Never select a paid fallback or call a billing API.
# Keep upstream evidence validation and preview semantics unchanged.
module NativeAutoSingleAttempt
  ERROR_KINDS = {
    'quota_exceeded' => 'quota_denied', 'billing_quota_exceeded' => 'quota_denied',
    'monthly_quota_exceeded' => 'quota_denied', 'rate_limit' => 'rate_limited',
    'rate_limit_exceeded' => 'rate_limited', 'authentication_error' => 'authentication',
    'unauthorized' => 'authentication', 'session_limit_exceeded' => 'session_limit',
    'provider_error' => 'provider_failure'
  }.freeze

  # This is diagnostic only: a quota code does not prove monthly account exhaustion.
  def boxweave_metrics
    outcome = case @outcome
              when 'reply', 'silent', 'quiet', 'duplicate_closed', 'closed_out_of_scope',
                   'moved_to_issue', /\Aclosed_as_/ then 'decision_validated'
              when 'skipped' then 'skipped'
              when 'error' then 'failed'
              else 'unknown'
              end
    reason = if outcome == 'failed'
               if @boxweave_error_kind
                 @boxweave_error_kind
               elsif @model_failure_reason.to_s.start_with?('Copilot unavailable (exit 124;')
                 'timeout'
               elsif @model_failure_reason == 'the model finished without calling submit_decision'
                 'no_decision'
               else
                 'unclassified_failure'
               end
             end
    calls = @boxweave_invocations.to_i
    usage = @usage || []
    input, output = calls.zero? ? [0, 0] : (usage.any? ? usage.transpose.map(&:sum) : [nil, nil])
    { schema: 2, status: outcome, failure_kind: reason, mode: (@environment || {}).fetch('TRIAGE_MODE', 'preview'), published: false,
      cli_invocations: calls, model_calls: @model_calls.to_i,
      decision_present: !!(@tool_ledger || {})['decision'],
      input_tokens: input, output_tokens: output, billed_credits: nil }
  end

  private

  def ask_model(prompt)
    @boxweave_invocations = @boxweave_invocations.to_i + 1
    ask_copilot(prompt)
  end

  def ask_again(_prompt, _bytes)
    nil
  end

  def copilot_events(output)
    events = super
    events.each do |event|
      next unless event['type'] == 'session.error' && event['data'].is_a?(Hash)

      code = event['data']['errorType'] || event['data']['code']
      @boxweave_error_kind ||= ERROR_KINDS[code] if code.is_a?(String)
    end
    events
  end
end

def run_native_preview(engine_path, environment = ENV)
  unless environment['TRIAGE_MODEL'] == 'auto' &&
         environment.fetch('TRIAGE_ENGINE', 'copilot') == 'copilot' &&
         environment['TRIAGE_DRY_RUN'] == 'true' &&
         environment['TRIAGE_REVIEWS'] == 'off' &&
         environment['TRIAGE_FALLBACK_API_KEY'].to_s.empty? &&
         environment['TRIAGE_API_KEY'].to_s.empty?
    abort 'Native Auto preview policy refused; no model started.'
  end

  # Never let upstream fall back to a fresh report without a reserved identity.
  abort 'Prepared report missing; no model started.' unless File.file?(environment.fetch('TRIAGE_PREPARED_PATH'))
  mode = environment.fetch('TRIAGE_MODE', 'preview')
  abort 'invalid runtime mode' unless %w[preview apply].include?(mode)
  if mode == 'apply'
    abort 'publication not enabled' unless environment['BOXWEAVE_TRIAGE_APPLY_ENABLED'] == 'true' &&
      %w[issue discussion pull_request].include?(environment['TRIAGE_KIND'])
    abort 'PR publication not enabled' if environment['TRIAGE_KIND'] == 'pull_request' &&
      environment['BOXWEAVE_TRIAGE_PRS_ENABLED'] != 'true'
  end
  require File.expand_path(engine_path)
  ConversationState.prepend(BoxWeaveConversation)
  IssueAssessment.prepend(BoxWeaveTargetGuard)
  IssueAssessment.prepend(BoxWeaveStateWitness)
  IssueAssessment.prepend(BoxWeaveCapture)
  IssueAssessment.prepend(NativeAutoSingleAttempt)
  assessment = IssueAssessment.new
  assessment.run
  result = assessment.boxweave_metrics
  path = environment.fetch('TRIAGE_OUTCOME_PATH')
  File.write(path, JSON.generate(result) + "\n", perm: 0o600)
  if mode == 'apply' && result[:status] == 'decision_validated' && File.file?(environment.fetch('TRIAGE_PLAN_PATH'))
    assessment.boxweave_state_witness
    receipt = JSON.parse(File.read(environment.fetch('TRIAGE_ATTEMPT_PATH')))
    File.open(environment.fetch('GITHUB_OUTPUT'), 'a') do |output|
      output.puts("plan_ready=true\nplan_name=ct-plan-v1-#{receipt.fetch('kind')}-#{receipt.fetch('number')}-#{receipt.fetch('work_sha256')}-#{receipt.fetch('run_id')}")
    end
  end
  puts "CT_OUTCOME=#{result[:status]} failure=#{result[:failure_kind] || 'none'} invocations=#{result[:cli_invocations]}"
  exit(assessment.failed? ? 1 : 0)
end

run_native_preview(ARGV.fetch(0)) if $PROGRAM_NAME == __FILE__
