# frozen_string_literal: true

require 'yaml'
require 'json'
require 'open3'

abort 'label check not authorized' unless ENV['TRIAGE_MODE'] == 'apply' &&
  ENV['BOXWEAVE_TRIAGE_APPLY_ENABLED'] == 'true' && %w[issue pull_request].include?(ENV['TRIAGE_KIND']) &&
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
abort "configured labels missing; maintainer must restore: #{missing.join(', ')}" unless missing.empty?
puts "CT_LABELS=READY count=#{labels.length}"
