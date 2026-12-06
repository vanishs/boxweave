# frozen_string_literal: true

require_relative 'publication'
require File.expand_path(ARGV.fetch(0))

abort 'publication disabled' unless ENV['TRIAGE_MODE'] == 'apply' && ENV['BOXWEAVE_TRIAGE_APPLY_ENABLED'] == 'true' &&
  ENV['GITHUB_REPOSITORY'] == 'vanishs/boxweave' && ENV['GITHUB_REF'] == 'refs/heads/v1' &&
  ENV['GITHUB_RUN_ATTEMPT'] == '1' && ENV['COPILOT_GITHUB_TOKEN'].to_s.empty? &&
  ENV['TRIAGE_REVIEWS'] == 'off'
abort 'discussion publication disabled' if ENV['TRIAGE_KIND'] == 'discussion' && ENV['BOXWEAVE_TRIAGE_DISCUSSIONS_ENABLED'] != 'true'
abort 'PR publication disabled' if ENV['TRIAGE_KIND'] == 'pull_request' && ENV['BOXWEAVE_TRIAGE_PRS_ENABLED'] != 'true'

class BoxWeavePublisher < IssueAssessment
  prepend BoxWeaveTargetGuard

  def apply(plan)
    BoxWeavePublication.validate_plan!(plan)
    allowed = @config.fetch('labels').keys
    unless plan.fetch('effects').all? { |effect| (effect.fetch('names', []) - allowed).empty? }
      raise BoxWeavePublication::Error, 'publication label is no longer allowed'
    end
    @boxweave_expected_pr_head = plan.fetch('item').fetch('headRefOid') if plan['kind'] == 'pull_request'
    @boxweave_publication_readback = true
    @tool_ledger = plan.fetch('ledger')
    @runner = BoxWeavePublication::Runner.new(plan, read: -> { read_report.first },
      send: lambda { |operation, input|
        decision = plan.fetch('decision')
        if operation == 'closeIssue' && decision['close_as'] == 'fixed' &&
           !BoxWeavePublication.verified_fixed_release?(decision, @tool_ledger, verify: BoxWeavePublication.method(:read_verified_release))
          raise BoxWeavePublication::Error, 'verified stable receipt changed before closure'
        end
        mutate(operation, **input.transform_keys(&:to_sym))
      },
      evidence: -> { verify_evidence(plan.fetch('decision')) })
    @runner.execute
  end

  def witness(status)
    { schema: 1, status: status, published: status == 'verified' && @runner &&
        @runner.completed.any? { |effect| effect['disposition'] != 'already_present' },
      completed: @runner ? @runner.completed : [], recovered: @runner ? @runner.recovered : [] }
  end
end

publisher = nil
begin
  plan = JSON.parse(File.read(ENV.fetch('TRIAGE_PLAN_PATH')))
  witness = JSON.parse(File.read(ENV.fetch('TRIAGE_PLAN_WITNESS_PATH')))
  receipt = JSON.parse(File.read(ENV.fetch('TRIAGE_ATTEMPT_PATH')))
  run_id = Integer(ENV.fetch('GITHUB_RUN_ID'))
  kind, number = ENV.fetch('TRIAGE_KIND'), Integer(ENV.fetch('TRIAGE_NUMBER'))
  unless plan['schema'] == 1 && witness['schema'] == 1 && receipt['mode'] == 'apply' &&
         [plan, witness, receipt].all? { |entry| entry['kind'] == kind && entry['number'] == number &&
           entry['run_id'] == run_id && entry['work_sha256'] == receipt['work_sha256'] } &&
         witness['plan_sha256'] == BoxWeavePublication.digest(plan) &&
         witness['effects'] == plan.fetch('effects').map { |effect| BoxWeavePublication.public_effect(effect) }
    raise BoxWeavePublication::Error, 'publication intent mismatch'
  end
  BoxWeavePublication.assert_target!(plan.fetch('item'), kind, number)
  publisher = BoxWeavePublisher.new
  publisher.apply(plan)
  result = publisher.witness('verified')
  result[:work_sha256] = receipt['work_sha256']
  File.write(ENV.fetch('TRIAGE_PUBLICATION_PATH'), JSON.generate(result) + "\n", perm: 0o600)
  puts "CT_PUBLICATION=VERIFIED effects=#{result[:completed].length} recovered=#{result[:recovered].length}"
rescue StandardError
  result = publisher ? publisher.witness('needs_review') : { schema: 1, status: 'needs_review', published: false, completed: [], recovered: [] }
  File.write(ENV.fetch('TRIAGE_PUBLICATION_PATH'), JSON.generate(result) + "\n", perm: 0o600)
  abort 'CT_PUBLICATION=NEEDS_REVIEW (inspect original plan and live effects; no automatic replay)'
end
