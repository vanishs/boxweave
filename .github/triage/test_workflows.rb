# frozen_string_literal: true

require 'yaml'

# Assert wiring, not just the existence of helper files. No runtime or secret.
root = File.expand_path('..', __dir__)
main = YAML.safe_load_file(File.join(root, 'workflows', 'copilot-triage.yml'))
shared = YAML.safe_load_file(File.join(root, 'workflows', 'copilot-triage-assess.yml'))
jobs = main.fetch('jobs')
required = %w[validate receipt-transport-test encrypted-handoff-test preview-runtime-probe discover-prs assess apply-issue apply-pr apply-discussion reconcile-publication board-maintenance preview-maintenance-issue apply-maintenance-issue]
raise 'missing workflow lane' unless (required - jobs.keys).empty?

%w[assess apply-issue apply-pr apply-discussion preview-maintenance-issue apply-maintenance-issue].each do |name|
  raise "duplicate runtime for #{name}" unless jobs[name]['uses'] == './.github/workflows/copilot-triage-assess.yml'
end
pr = jobs.fetch('apply-pr')
raise 'PR writes not independently gated' unless pr['if'].include?("vars.BOXWEAVE_TRIAGE_PRS_ENABLED == 'true'") &&
  pr['if'].include?("vars.BOXWEAVE_TRIAGE_APPLY_ENABLED == 'true'") && pr['if'].include?("github.event_name == 'schedule'")
raise 'PR authority broader than intended' unless pr['permissions']['pull-requests'] == 'write' &&
  pr['permissions'].select { |_, value| value == 'write' }.keys == ['pull-requests']
raise 'preview has write authority' if jobs['assess']['permissions'].value?('write')
raise 'unsafe PR target event' if (main['on'] || main[true]).key?('pull_request_target')
target = shared.fetch('jobs').fetch('target')
steps = target.fetch('steps')
publish_job = shared.fetch('jobs').fetch('publish')
publish_steps = publish_job.fetch('steps')
names = steps.filter_map { |step| step['name'] }
publish_names = publish_steps.filter_map { |step| step['name'] }
raise 'assessment job has write authority' if target.fetch('permissions').value?('write')
raise 'publisher receives Copilot secret' if publish_job.to_s.include?('COPILOT_GITHUB_TOKEN')
raise 'publisher lacks dependency' unless publish_job['needs'] == 'target'
raise 'target lease ends before publication' unless %w[assess apply-issue apply-pr apply-discussion preview-maintenance-issue apply-maintenance-issue].all? { |lane| jobs[lane].dig('concurrency', 'group').to_s.start_with?('copilot-triage-') }
sequence = ['Resolve eligible report before AI setup', 'Prepare report without Copilot credentials',
            'Check persistent attempt receipts', 'Persist attempt reservation before inference',
            'Confirm reservation is visible before spending credits', 'Preview decision without publishing',
            'Persist sanitized publication intent', 'Confirm publication intent visibility',
            'Seal plan for independent publisher', 'Upload encrypted short-lived handoff', 'Confirm encrypted handoff visibility']
indices = sequence.map { |name| names.index(name) || raise("missing runtime step: #{name}") }
raise 'runtime order changed' unless indices == indices.sort && indices.uniq.length == indices.length
sequence = ['Confirm original target and encrypted artifact', 'Download encrypted handoff from this run',
            'Authenticate and open local handoff', 'Recheck stable release before publishing',
            'Apply validated plan without Copilot credentials', 'Persist publication outcome', 'Persist conversation state',
            'Confirm conversation state visibility']
indices = sequence.map { |name| publish_names.index(name) || raise("missing publisher step: #{name}") }
raise 'publisher order changed' unless indices == indices.sort && indices.uniq.length == indices.length
publisher = publish_steps.find { |step| step['id'] == 'publish' }
raise 'publisher receives Copilot credentials' if publisher.fetch('env').key?('COPILOT_GITHUB_TOKEN')
raise 'PR publisher gate missing' unless publisher.fetch('env').key?('BOXWEAVE_TRIAGE_PRS_ENABLED')
checkout = steps.find { |step| step['name'] == 'Checkout trusted BoxWeave policy and evidence' }
raise 'untrusted checkout ref' unless checkout.dig('with', 'ref') == '${{ github.sha }}'
board = jobs.fetch('board-maintenance')
raise 'board repository write authority' if board['permissions'].value?('write')
raise 'board has a Copilot secret' if board.to_s.include?('COPILOT_GITHUB_TOKEN')
raise 'board not guarded' unless board['if'].include?("github.ref == 'refs/heads/v1'") &&
  board['if'].include?('BOXWEAVE_TRIAGE_PAUSED')
maintenance = jobs.fetch('apply-maintenance-issue')
raise 'maintenance bypasses serialized PR lane' unless maintenance['needs'].include?('apply-pr') && maintenance['needs'].include?('assess')
raise 'maintenance issue write boundary changed' unless maintenance['permissions'].select { |_, value| value == 'write' }.keys == ['issues']
raise 'release write credential leaked' if maintenance.to_s.include?('BOXWEAVE_RELEASE_APP') || jobs['discover-prs'].to_s.include?('COPILOT_GITHUB_TOKEN')
raise 'manual inventory accidentally calls model' unless jobs['assess']['if'].include?("inputs.kind != 'backfill'")
raise 'release readback missing' unless publish_names.include?('Recheck stable release before publishing')
raise 'maintenance batch classifier missing' unless jobs['apply-maintenance-issue']['needs'].include?('maintenance-batch-gate') &&
  jobs['preview-maintenance-issue']['needs'].include?('maintenance-batch-gate')
raise 'maintenance index authority is not read-only' if jobs['discover-prs']['permissions'].value?('write')
%w[receipt-transport-test encrypted-handoff-test preview-runtime-probe].each do |lane|
  raise "unsafe hosted probe #{lane}" if jobs[lane]['permissions'].value?('write') || jobs[lane].to_s.include?('COPILOT_GITHUB_TOKEN') ||
    jobs[lane].to_s.include?('secrets.')
end
puts 'Shared CT workflow wiring and permission boundaries PASS'

# Operational reports must never acquire independent authority or become a
# prerequisite for the publication/state protocol.
[[steps, 'Summarize assessment metadata'], [publish_steps, 'Summarize publication metadata']].each do |lane, name|
  summary = lane.last
  raise "missing metadata summary #{name}" unless summary['name'] == name &&
    summary['continue-on-error'] == true && summary['if'].include?('always()') &&
    summary['run'] == 'python3 subject/.github/triage/run_summary.py'
  raise 'summary secret' if summary.to_s.include?('secrets.') || summary.to_s.include?('github.token')
end
raise 'unexpected paid fallback' unless steps.find { |step| step['id'] == 'preview' }.fetch('env').values_at(
  'TRIAGE_MODEL', 'TRIAGE_REVIEWS', 'TRIAGE_FALLBACK_API_KEY', 'TRIAGE_API_KEY') == ['auto', 'off', '', '']
puts 'CT reporting isolation and native Auto policy PASS'
