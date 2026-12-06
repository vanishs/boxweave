# frozen_string_literal: true

require 'json'
require 'open3'
require 'time'
require 'yaml'
require_relative 'state_adapter'

module BoxWeaveBoardPolicy
  PREFIX = 'CT: '
  CI_TITLE = '[BoxWeave CT] v1 core Quality Gate failing'
  CI_BODY = 'Managed by BoxWeave Copilot Triage. <!-- boxweave-ct-ci:v1-core -->'

  def self.author?(node)
    author = node['author'] || {}
    login = author['login']
    author['__typename'] == 'User' && login.is_a?(String) && !login.empty? &&
      login.downcase != 'vanishs' && !login.downcase.end_with?('[bot]')
  end

  def self.managed?(item)
    return false unless item

    step = item['next'] || {}
    status = item['status'] || {}
    step['text'].to_s.start_with?(PREFIX) && step['updatedAt'].is_a?(String) &&
      status['updatedAt'].is_a?(String) && step['updatedAt'] >= status['updatedAt']
  end

  def self.eligible?(node, pull)
    author?(node) && (!pull || (node['baseRefName'] == 'v1' && node['isDraft'] == false))
  end
end

def run_boxweave_board(engine)
  require File.join(File.expand_path(engine), 'lib', 'board_sweep')
  load File.join(__dir__, 'board_adapter.rb')
  unless ENV['GITHUB_REPOSITORY'] == 'vanishs/boxweave' && ENV['GITHUB_REF'] == 'refs/heads/v1' &&
         ENV['GITHUB_RUN_ATTEMPT'] == '1' && %w[schedule workflow_dispatch].include?(ENV['GITHUB_EVENT_NAME']) &&
         ['', 'false'].include?(ENV.fetch('BOXWEAVE_TRIAGE_PAUSED', '').downcase)
    abort 'board ingress refused'
  end
  if ENV['GITHUB_EVENT_NAME'] == 'workflow_dispatch'
    event = JSON.parse(File.read(ENV.fetch('GITHUB_EVENT_PATH')))
    abort 'board dispatch refused' unless ENV['GITHUB_ACTOR'] == 'vanishs' &&
      %w[board board_apply].include?(event.dig('inputs', 'kind'))
  end
  if ENV['TRIAGE_PROJECT_TOKEN'].to_s.empty? || ENV['BOXWEAVE_TRIAGE_PROJECT_URL'].to_s.empty?
    puts 'CT_BOARD=SKIP (project URL or credential missing)'
    return true
  end
  url = ENV.fetch('BOXWEAVE_TRIAGE_PROJECT_URL')
  abort 'only a dedicated vanishs user project is supported' unless url.match?(%r{\Ahttps://github\.com/users/vanishs/projects/[1-9]\d*/?\z})
  dry = ENV['TRIAGE_DRY_RUN'] == 'true'
  abort 'board writes not enabled' unless dry || ENV['BOXWEAVE_TRIAGE_BOARD_ENABLED'] == 'true'
  abort 'no independent read credential' if ENV['GH_TOKEN'].to_s.empty?
  abort 'Copilot credential forbidden in board maintenance' unless ENV['COPILOT_GITHUB_TOKEN'].to_s.empty?

  BoxWeaveBoardSweep.new(ENV).run
end

exit(run_boxweave_board(ARGV.fetch(0)) ? 0 : 1) if $PROGRAM_NAME == __FILE__
