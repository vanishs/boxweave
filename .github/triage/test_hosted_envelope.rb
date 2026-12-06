# frozen_string_literal: true
require_relative 'plan_envelope'
abort 'fixture is PR-only' unless ENV['GITHUB_EVENT_NAME'] == 'pull_request'
aad = "ct-test:#{ENV.fetch('GITHUB_RUN_ID')}:#{ENV.fetch('GITHUB_RUN_ATTEMPT')}:#{ENV.fetch('GITHUB_SHA')}"
key = Base64.strict_encode64('t' * 32)
data = BoxWeavePlanEnvelope::PATHS.keys.to_h { |field| [field, { 'fixture' => field, 'synthetic' => true }] }
path = File.join(ENV.fetch('RUNNER_TEMP'), 'ct-envelope-probe.json')
case ARGV.fetch(0)
when 'seal'
  File.write(path, BoxWeavePlanEnvelope.seal(data, key, aad))
when 'open'
  raise 'hosted handoff changed' unless BoxWeavePlanEnvelope.open(File.read(path), key, aad) == data
  puts 'CT_HOSTED_ENVELOPE=PASS (real independent-runner encrypted artifact transfer; synthetic key and contents)'
else
  abort 'invalid fixture command'
end
