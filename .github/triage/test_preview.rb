# frozen_string_literal: true

require_relative 'run_preview'
require 'open3'
require 'rbconfig'

# Real subprocess boundary with a synthetic CLI response, no credentials or network.
# The pinned-engine adapter itself is exercised separately in test_runtime.rb.
class FakeAssessment
  prepend NativeAutoSingleAttempt

  def initialize(kind)
    @kind = kind
    @usage = []
    @model_calls = 1
  end

  def invoke
    result = ask_model('fixture') || ask_again('fixture', 7)
    @outcome = result ? 'silent' : 'error'
    result
  end

  private

  def ask_copilot(_prompt)
    script = <<~'RUBY'
      require 'json'
      kind = ARGV.fetch(0)
      if kind == 'timeout'
        exit 124
      elsif kind == 'no_decision' || kind == 'success'
        puts JSON.generate(type: 'result', exitCode: 0)
        exit 0
      elsif kind == 'cancelled'
        Process.kill('TERM', Process.pid)
      else
        puts JSON.generate(type: 'session.error', data: {errorType: kind, message: 'fixture; do not infer from message'})
        exit 1
      end
    RUBY
    out, _err, status = Open3.capture3(RbConfig.ruby, '-e', script, @kind)
    copilot_events(out)
    return '{"decision":"silent"}' if status.success? && @kind == 'success'

    @model_failure_reason = if status.success?
                              'the model finished without calling submit_decision'
                            else
                              "Copilot unavailable (exit #{status.exitstatus}; fixture)"
                            end
    nil
  end

  def copilot_events(output)
    output.lines.map { |line| JSON.parse(line) }
  end

  def ask_model(_prompt)
    raise 'upstream retry/fallback used'
  end

  def ask_again(_prompt, _bytes)
    raise 'upstream second assessment used'
  end
end

{
  'quota_exceeded' => 'quota_denied', 'monthly_quota_exceeded' => 'quota_denied',
  'rate_limit_exceeded' => 'rate_limited', 'authentication_error' => 'authentication',
  'session_limit_exceeded' => 'session_limit', 'provider_error' => 'provider_failure',
  'timeout' => 'timeout', 'no_decision' => 'no_decision',
  'cancelled' => 'unclassified_failure', 'unknown' => 'unclassified_failure',
  'success' => nil
}.each do |kind, failure|
  assessment = FakeAssessment.new(kind)
  result = assessment.invoke
  metrics = assessment.boxweave_metrics
  raise "wrong result for #{kind}" unless !!result == (kind == 'success')
  raise "unexpected retry for #{kind}" unless metrics[:cli_invocations] == 1
  raise "wrong failure classification for #{kind}" unless metrics[:failure_kind] == failure
  raise 'claimed billing or publication' unless metrics[:billed_credits].nil? && !metrics[:published]
end
puts 'Native Auto subprocess failure and single-attempt regression PASS (11 cases)'
