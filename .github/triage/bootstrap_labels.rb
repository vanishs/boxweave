# frozen_string_literal: true

require 'yaml'
require 'json'
require 'open3'

abort 'label setup not authorized' unless ENV['TRIAGE_MODE'] == 'apply' &&
  ENV['BOXWEAVE_TRIAGE_APPLY_ENABLED'] == 'true' && ENV['TRIAGE_KIND'] == 'issue' &&
  ENV['GITHUB_REPOSITORY'] == 'vanishs/boxweave' && ENV['GITHUB_REF'] == 'refs/heads/v1'
policy = YAML.safe_load_file('.github/triage.yml')
labels = policy.fetch('labels')
route = 'repos/vanishs/boxweave/labels'
read_labels = lambda do
  output, _error, status = Open3.capture3('gh', 'api', "#{route}?per_page=100")
  abort 'label inventory unavailable' unless status.success?
  JSON.parse(output)
end
current = read_labels.call
missing = labels.keys - current.map { |label| label.fetch('name') }
abort 'label inventory exceeds pinned engine bound' if missing.any? && current.length >= 100
missing.each do |name|
  body = JSON.generate(name: name, color: 'ededed', description: labels.fetch(name)[0, 100])
  _out, _error, _status = Open3.capture3('gh', 'api', route, '--method', 'POST', '--input', '-', stdin_data: body)
  # A conflicting creation or a lost response is resolved by exact readback.
  abort 'configured label not confirmed' unless read_labels.call.any? { |label| label['name'] == name }
end
puts "CT_LABELS=READY count=#{labels.length}"
