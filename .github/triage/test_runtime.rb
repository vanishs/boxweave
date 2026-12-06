# frozen_string_literal: true

# Exact pinned engine, real CLI invocation boundary with a local fake executable.
# No GitHub API, no real Copilot token, no model requests.
require 'tmpdir'
require 'fileutils'
require_relative 'run_preview'
require File.expand_path(ARGV.fetch(0))

class RuntimeProbe < IssueAssessment
  prepend NativeAutoSingleAttempt

  def initialize
    @environment = ENV.to_h.merge('COPILOT_GITHUB_TOKEN' => 'fixture-not-a-token', 'TRIAGE_MODEL' => 'auto',
                                   'TRIAGE_REASONING_EFFORT' => 'default', 'TRIAGE_DRY_RUN' => 'true')
    @usage = []
    @model_calls = 1
    @tool_ledger = { 'calls' => 0 }
  end

  def invoke
    response = ask_model('fixture') || ask_again('fixture', 7)
    @outcome = response ? 'silent' : 'error'
    response
  end

  private

  def system_prompt = 'fixture'
  def tools_settings(_directory) = {}
  def tools_command(_settings_path) = [RbConfig.ruby, '-e', 'exit 0']
  def report(_message); end
end

Dir.mktmpdir('ct-fake-runtime-') do |directory|
  executable = File.join(directory, 'copilot')
  File.write(executable, <<~'RUBY')
    #!/usr/bin/env ruby
    require 'json'
    kind = ENV.fetch('CT_TEST_FAILURE')
    if kind == 'no_decision' || kind == 'success'
      ledger = kind == 'success' ? {'calls'=>1, 'decision'=>{'fixture'=>true}} : {'calls'=>0}
      File.write('evidence.json', JSON.generate(ledger))
      puts JSON.generate(type: 'assistant.message', data: {content: 'Done'})
      puts JSON.generate(type: 'result', exitCode: 0)
      exit 0
    end
    puts JSON.generate(type: 'session.error', data: {errorType: kind, message: 'synthetic failure'})
    exit(kind == 'timeout' ? 124 : 1)
  RUBY
  File.chmod(0o700, executable)
  previous = ENV['PATH']
  ENV['PATH'] = "#{directory}:#{previous}"
  begin
    {'quota_exceeded'=>'quota_denied', 'rate_limit_exceeded'=>'rate_limited',
     'authentication_error'=>'authentication', 'provider_error'=>'provider_failure',
     'timeout'=>'timeout', 'no_decision'=>'no_decision', 'success'=>nil}.each do |kind, expected|
      ENV['CT_TEST_FAILURE'] = kind == 'timeout' ? 'timeout' : kind
      assessment = RuntimeProbe.new
      result = assessment.invoke
      metrics = assessment.boxweave_metrics
      raise "runtime result mismatch: #{kind}" unless !!result == (kind == 'success')
      raise "runtime classification mismatch: #{kind}: #{metrics.inspect}" unless metrics[:failure_kind] == expected
      raise "runtime retried: #{kind}" unless metrics[:cli_invocations] == 1
    end
  ensure
    ENV['PATH'] = previous
    ENV.delete('CT_TEST_FAILURE')
  end
end
puts 'Pinned upstream fake-CLI runtime regression PASS (7 cases)'
