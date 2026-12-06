# frozen_string_literal: true
# Pinned-engine subprocess integration. All GitHub and Copilot interactions
# are isolated in a local fixture; no external identities, tokens or AI.
require 'json'
require 'tmpdir'
require 'fileutils'
require 'open3'
require 'base64'
require 'digest'
require 'rbconfig'

ROOT = File.realpath(File.join(__dir__, '../..'))
TRIAGE = File.join(ROOT, '.github', 'triage')
ENGINE = File.realpath(ARGV.fetch(0))
RUN = '123'
SHA = 'a' * 40

def assert(value, message)
  raise message unless value
end

def json(path) = JSON.parse(File.read(path))

def execute(env, *command, success: true)
  output, error, status = Open3.capture3(env, *command, chdir: ROOT, unsetenv_others: true)
  raise "fixture #{File.basename(command[0])}: #{output}\n#{error}" if status.success? != success
  output
end

def script(path, body)
  File.write(path, "#!/usr/bin/env ruby\n" + body)
  File.chmod(0o700, path)
end

def runner_env(common, runner)
  %w[copilot-triage-receipt ct-plan ct-state ct-envelope].each { |dir| FileUtils.mkdir_p(File.join(runner, dir)) }
  common.merge('RUNNER_TEMP' => runner, 'GITHUB_OUTPUT' => File.join(runner, 'output'),
    'GITHUB_STEP_SUMMARY' => File.join(runner, 'summary'), 'TRIAGE_STATE_DIR' => File.join(runner, 'local-state'),
    'TRIAGE_PREPARED_PATH' => File.join(runner, 'prepared.json'),
    'TRIAGE_RECEIPT_DIR' => File.join(runner, 'copilot-triage-receipt'),
    'TRIAGE_ATTEMPT_PATH' => File.join(runner, 'copilot-triage-receipt', 'attempt.json'),
    'TRIAGE_OUTCOME_PATH' => File.join(runner, 'copilot-triage-receipt', 'outcome.json'),
    'TRIAGE_PLAN_PATH' => File.join(runner, 'ct-local-plan.json'),
    'TRIAGE_PLAN_WITNESS_PATH' => File.join(runner, 'ct-plan', 'plan.json'),
    'TRIAGE_STATE_WITNESS_PATH' => File.join(runner, 'ct-state', 'state.json'),
    'TRIAGE_PUBLICATION_PATH' => File.join(runner, 'ct-plan', 'publication.json'))
end

Dir.mktmpdir('ct-full-runtime-') do |root|
  bin = File.join(root, 'bin')
  FileUtils.mkdir_p(bin)
  script(File.join(bin, 'gh'), <<~'RUBY')
    require 'json'
    path = ENV.fetch('CT_FIXTURE_GITHUB')
    state = JSON.parse(File.read(path))
    token = ENV.fetch('GH_TOKEN')
    abort 'unexpected credential' unless %w[fixture-read fixture-write].include?(token)
    abort 'unexpected gh command' unless ARGV.shift == 'api'
    endpoint = ARGV.include?('graphql') ? 'graphql' : ARGV.find { |arg| arg.start_with?('repos/') }
    abort 'unexpected endpoint' unless endpoint
    if endpoint == 'graphql'
      request = JSON.parse(STDIN.read)
      query = request.fetch('query')
      if query.start_with?('mutation')
        abort 'read phase attempted write' unless token == 'fixture-write'
        abort 'publisher has model credential' unless ENV['COPILOT_GITHUB_TOKEN'].to_s.empty?
        operation = query[/\{\s*(\w+)\(input:/, 1]
        input = request.fetch('variables').fetch('input')
        item = state.fetch('item')
        case operation
        when 'addLabelsToLabelable'
          abort 'wrong label target' unless input['labelableId'] == item['id']
          item['labels']['nodes'] |= state['labels'].select { |l| input['labelIds'].include?(l['id']) }.map { |l| { 'name' => l['name'] } }
        when 'addComment'
          abort 'wrong comment target' unless input['subjectId'] == item['id']
          item['comments']['nodes'] << { 'id' => 'C_fixture_bot', 'authorAssociation' => 'NONE',
            'author' => { '__typename' => 'Bot', 'login' => 'github-actions[bot]' },
            'createdAt' => '2026-12-06T00:01:00Z', 'body' => input.fetch('body') }
        when 'closeIssue'
          abort 'wrong close target' unless input['issueId'] == item['id'] && input['stateReason'] == 'COMPLETED'
          item['closed'] = true
          item['stateReason'] = 'COMPLETED'
        else
          abort "unexpected mutation #{operation}"
        end
        state['writes'] << operation
        File.write(path, JSON.generate(state))
        abort 'fixture lost response after commit' if operation == 'addComment' && ENV['CT_FIXTURE_LOST'] == 'true'
        puts JSON.generate('data' => { operation => { 'clientMutationId' => nil } })
      else
        abort 'unexpected report read' unless request.dig('variables', 'number') == 42
        puts JSON.generate('data' => { 'repository' => { 'id' => 'R_fixture',
          'labels' => { 'nodes' => state.fetch('labels') }, 'issue' => state.fetch('item') } })
      end
    elsif endpoint.include?('/releases?')
      puts '[]'
    elsif endpoint.end_with?('/issues/42')
      puts JSON.generate('number' => 42, 'state' => state['item']['closed'] ? 'closed' : 'open',
        'user' => { 'login' => 'contributor', 'type' => 'User' }, 'node_id' => 'I_fixture')
    elsif endpoint.include?('/actions/artifacts?')
      name = endpoint[/[?&]name=([^&]+)/, 1]
      if name == ENV['CT_FIXTURE_STATE_NAME'] && ENV['CT_FIXTURE_STATE_ARCHIVE']
        archive = ENV.fetch('CT_FIXTURE_STATE_ARCHIVE')
        puts JSON.generate('total_count' => 1, 'artifacts' => [{ 'name' => name, 'id' => 700,
          'expired' => false, 'size_in_bytes' => File.size(archive),
          'workflow_run' => { 'id' => 123, 'repository_id' => 1428014084, 'head_repository_id' => 1428014084,
            'head_branch' => 'v1', 'head_sha' => 'a' * 40 } }])
      else
        puts '{"total_count":0,"artifacts":[]}'
      end
    elsif endpoint.include?('/actions/runs/123/attempts/1/jobs')
      puts JSON.generate('total_count' => 1, 'jobs' => [{ 'name' => 'apply-maintenance-issue (42) / ct-publish-42',
        'status' => 'completed', 'conclusion' => 'success', 'steps' => [
          { 'name' => 'Persist conversation state', 'conclusion' => 'success' }] }])
    elsif endpoint.end_with?('/actions/runs/123/attempts/1')
      puts JSON.generate('id' => 123, 'workflow_id' => 442648851, 'path' => '.github/workflows/copilot-triage.yml',
        'event' => 'schedule', 'head_branch' => 'v1', 'run_attempt' => 1, 'head_sha' => 'a' * 40, 'status' => 'completed',
        'repository' => { 'id' => 1428014084 }, 'head_repository' => { 'id' => 1428014084 })
    elsif endpoint.end_with?('/actions/artifacts/700/zip')
      STDOUT.binmode
      STDOUT.write(File.binread(ENV.fetch('CT_FIXTURE_STATE_ARCHIVE')))
    else
      abort "unexpected fixture endpoint #{endpoint}"
    end
  RUBY
  script(File.join(bin, 'copilot'), <<~'RUBY')
    require 'json'
    require 'open3'
    abort 'model inherited GitHub token' unless ENV['GH_TOKEN'].to_s.empty? && ENV['GITHUB_TOKEN'].to_s.empty?
    abort 'model inherited handoff key' unless ENV['TRIAGE_PLAN_KEY'].to_s.empty?
    abort 'wrong model credential' unless ENV['COPILOT_GITHUB_TOKEN'] == 'fixture-model'
    server = JSON.parse(ARGV.fetch(ARGV.index('--additional-mcp-config') + 1)).fetch('mcpServers').fetch('triage')
    args = server.fetch('args')
    settings = JSON.parse(File.read(args.last))
    abort 'evidence token not read-only' unless settings['token'] == 'fixture-read'
    decision = { 'labels' => ['bug'], 'reply' => nil, 'comment' => 'Thanks for confirming the problem is resolved.',
      'sources' => [], 'related_issue' => nil, 'relationship' => nil, 'mute' => false,
      'close_as' => 'resolved', 'remove_labels' => [], 'candidate_fix' => nil }
    request = { jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name: 'submit_decision', arguments: decision } }
    response, error, status = Open3.capture3(server.fetch('command'), *args, stdin_data: JSON.generate(request) + "\n")
    abort "pinned tool server refused fixture: #{response} #{error}" unless status.success? &&
      !JSON.parse(response).dig('result', 'isError') && JSON.parse(File.read(settings.fetch('ledger_path')))['decision']
    puts JSON.generate(type: 'assistant.message', data: { content: 'Done' })
    puts JSON.generate(type: 'result', exitCode: 0)
  RUBY
  event = File.join(root, 'event.json')
  File.write(event, JSON.generate('repository' => { 'full_name' => 'vanishs/boxweave', 'id' => 1428014084, 'private' => false }))
  common = { 'PATH' => "#{bin}:#{ENV.fetch('PATH')}", 'HOME' => root, 'LANG' => 'C.UTF-8',
    'GITHUB_REPOSITORY' => 'vanishs/boxweave', 'GITHUB_REF' => 'refs/heads/v1',
    'GITHUB_SHA' => SHA, 'GITHUB_RUN_ID' => RUN, 'GITHUB_RUN_ATTEMPT' => '1',
    'GITHUB_EVENT_NAME' => 'schedule', 'GITHUB_ACTOR' => 'vanishs', 'GITHUB_EVENT_PATH' => event,
    'TRIAGE_KIND' => 'issue', 'TRIAGE_NUMBER' => '42', 'TRIAGE_SCHEDULED_KIND' => 'issue',
    'TRIAGE_SCHEDULED_NUMBER' => '42', 'TRIAGE_RELEASE_ID' => '0', 'TRIAGE_MODE' => 'apply',
    'TRIAGE_PURPOSE' => 'ordinary', 'TRIAGE_CONTEXT_ID' => '0', 'TRIAGE_RECOVER_RUN' => '0',
    'BOXWEAVE_TRIAGE_APPLY_ENABLED' => 'true', 'TRIAGE_DRY_RUN' => 'true', 'TRIAGE_REVIEWS' => 'off',
    'TRIAGE_ENGINE' => 'copilot', 'TRIAGE_MODEL' => 'auto', 'TRIAGE_REASONING_EFFORT' => 'default',
    'TRIAGE_DEBOUNCE_SECONDS' => '0', 'TRIAGE_STATE_RESTORE' => 'true', 'TRIAGE_CAPTURE_PLAN' => 'true', 'GH_TOKEN' => 'fixture-read' }

  %w[normal lost_response stale].each do |scenario|
    github = File.join(root, "#{scenario}.json")
    item = { 'number' => 42, 'id' => 'I_fixture', 'url' => 'https://github.com/vanishs/boxweave/issues/42',
      'title' => 'Synthetic report', 'body' => 'The fixture problem.', 'closed' => false, 'stateReason' => nil,
      'author' => { '__typename' => 'User', 'login' => 'contributor' }, 'authorAssociation' => 'NONE',
      'reopenHistory' => { 'nodes' => [] }, 'assignees' => { 'totalCount' => 0 },
      'labels' => { 'nodes' => [] }, 'closedByPullRequestsReferences' => { 'nodes' => [] },
      'timelineItems' => { 'nodes' => [] }, 'comments' => { 'pageInfo' => { 'hasPreviousPage' => false, 'startCursor' => nil },
        'nodes' => [{ 'id' => 'C_fixture_human', 'createdAt' => '2026-12-06T00:00:00Z',
          'body' => 'I resolved this problem now.', 'authorAssociation' => 'NONE',
          'author' => { '__typename' => 'User', 'login' => 'contributor' } }] } }
    labels = %w[bug documentation enhancement question].map { |name| { 'id' => "L_#{name}", 'name' => name } }
    File.write(github, JSON.generate('item' => item, 'labels' => labels, 'writes' => []))
    read = runner_env(common.merge('CT_FIXTURE_GITHUB' => github), File.join(root, "#{scenario}-read"))
    execute(read, 'python3', File.join(TRIAGE, 'gate.py'))
    assert(File.read(read.fetch('GITHUB_OUTPUT')).include?('eligible=true'), 'gate refused fixture')
    execute(read.merge('TRIAGE_PREPARE_ONLY' => 'true'), RbConfig.ruby, File.join(TRIAGE, 'prepare_runtime.rb'), ENGINE)
    execute(read, 'python3', File.join(TRIAGE, 'receipts.py'))
    receipt = json(read.fetch('TRIAGE_ATTEMPT_PATH'))
    execute(read.merge('COPILOT_GITHUB_TOKEN' => 'fixture-model'), RbConfig.ruby, File.join(TRIAGE, 'run_preview.rb'), ENGINE)
    assert(json(read.fetch('TRIAGE_OUTCOME_PATH'))['status'] == 'decision_validated', 'no validated decision')
    assert(json(github)['writes'].empty?, 'assessment wrote to GitHub')
    plan = json(read.fetch('TRIAGE_PLAN_PATH'))
    assert(plan['effects'].map { |effect| effect['operation'] } == %w[addLabelsToLabelable addComment closeIssue], 'wrong planned effects')
    assert(!File.read(read.fetch('GITHUB_STEP_SUMMARY')).include?('Thanks for confirming'), 'raw apply reply in summary')
    name = "ct-envelope-v1-issue-42-#{receipt.fetch('work_sha256')}-#{RUN}"
    secret = Base64.strict_encode64('z' * 32)
    execute(read.merge('TRIAGE_PLAN_KEY' => secret, 'TRIAGE_ENVELOPE_NAME' => name),
      RbConfig.ruby, File.join(TRIAGE, 'plan_envelope.rb'), 'seal')
    write = runner_env(common.merge('CT_FIXTURE_GITHUB' => github, 'GH_TOKEN' => 'fixture-write',
      'TRIAGE_DRY_RUN' => 'false', 'CT_FIXTURE_LOST' => (scenario == 'lost_response').to_s), File.join(root, "#{scenario}-write"))
    FileUtils.cp(File.join(read.fetch('RUNNER_TEMP'), 'ct-envelope', 'envelope.json'),
      File.join(write.fetch('RUNNER_TEMP'), 'ct-envelope', 'envelope.json'))
    execute(write.merge('TRIAGE_PLAN_KEY' => secret, 'TRIAGE_ENVELOPE_NAME' => name),
      RbConfig.ruby, File.join(TRIAGE, 'plan_envelope.rb'), 'open')
    assert(json(write.fetch('TRIAGE_PLAN_PATH')) == plan, 'handoff plan changed')
    if scenario == 'stale'
      changed = json(github)
      changed['item']['title'] = 'Human changed this after inference'
      File.write(github, JSON.generate(changed))
    end
    execute(write, RbConfig.ruby, File.join(TRIAGE, 'publish_plan.rb'), ENGINE, success: scenario != 'stale')
    outcome = json(write.fetch('TRIAGE_PUBLICATION_PATH'))
    if scenario == 'stale'
      assert(json(github)['writes'].empty? && outcome['status'] == 'needs_review', 'stale plan caused write')
      next
    end
    assert(json(github)['writes'] == %w[addLabelsToLabelable addComment closeIssue], 'effect missing or repeated')
    assert(json(github)['item']['closed'] && outcome['status'] == 'verified', 'closure readback failed')
    assert(outcome['recovered'].length == (scenario == 'lost_response' ? 1 : 0), 'lost response not reconciled')
    archive = File.join(root, "#{scenario}-state.zip")
    execute(read, 'python3', '-c', 'import sys,zipfile; z=zipfile.ZipFile(sys.argv[1],"w"); z.write(sys.argv[2],"state.json"); z.close()',
      archive, write.fetch('TRIAGE_STATE_WITNESS_PATH'))
    scope = 'vanishs/boxweave/issue/42/report'
    state_name = "ct-conversation-v1-issue-42-#{Digest::SHA256.hexdigest(scope)}"
    restored = File.join(root, "#{scenario}-restored")
    execute(read.merge('CT_FIXTURE_STATE_NAME' => state_name, 'CT_FIXTURE_STATE_ARCHIVE' => archive,
      'GITHUB_RUN_ID' => '124'), 'python3', File.join(TRIAGE, 'conversation_store.py'), scope, restored)
    recovered = json(File.join(restored, Digest::SHA256.hexdigest(scope) + '.json'))
    assert(recovered['processed'] && recovered['muted'] == false && recovered['replies'] == [], 'state recovery mismatch')
  end
end
puts 'P4.5 full pinned runtime PASS (prepare, MCP submission, receipt, encrypted handoff, closure, lost response, stale rejection, state restore)'
