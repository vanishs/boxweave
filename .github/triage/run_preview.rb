# frozen_string_literal: true

# Limit retries, not allowance. Never select a paid fallback or call a billing API.
# Keep the upstream validation, evidence, publishing and metrics code unchanged.
module NativeAutoSingleAttempt
  private

  def ask_model(prompt)
    ask_copilot(prompt)
  end

  def ask_again(_prompt, _bytes)
    nil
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

  require File.expand_path(engine_path)
  IssueAssessment.prepend(NativeAutoSingleAttempt)
  assessment = IssueAssessment.new
  assessment.run
  exit(assessment.failed? ? 1 : 0)
end

run_native_preview(ARGV.fetch(0)) if $PROGRAM_NAME == __FILE__
