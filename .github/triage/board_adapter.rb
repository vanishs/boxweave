# frozen_string_literal: true

# Reuse the pinned ProjectBoard and BoardSweep; no new model or review engine.
class BoxWeaveProjectBoard < ProjectBoard
  def set_priority(item_id, priority)
    set_option(item_id, PRIORITY_FIELD, PRIORITIES.fetch(priority))
  end

  def card_snapshot(item_id)
    query = <<~GRAPHQL
      query($id: ID!) {
        node(id: $id) { ... on ProjectV2Item {
          id isArchived project { id }
          status: fieldValueByName(name: "Status") { ... on ProjectV2ItemFieldSingleSelectValue { name updatedAt } }
          next: fieldValueByName(name: "Next step") { ... on ProjectV2ItemFieldTextValue { text updatedAt } }
        } }
      }
    GRAPHQL
    item = graphql(query, id: item_id).dig('data', 'node')
    raise Error, 'card identity unavailable' unless item && item['id'] == item_id && item.dig('project', 'id') == id

    item
  end

  def managed_drafts
    cursor = nil
    found = []
    20.times do
      query = <<~GRAPHQL
        query($id: ID!, $after: String) {
          node(id: $id) { ... on ProjectV2 { items(first: 100, after: $after) {
            pageInfo { hasNextPage endCursor }
            nodes {
              id isArchived content { ... on DraftIssue { title body } }
              status: fieldValueByName(name: "Status") { ... on ProjectV2ItemFieldSingleSelectValue { name } }
              priority: fieldValueByName(name: "Priority") { ... on ProjectV2ItemFieldSingleSelectValue { name } }
              next: fieldValueByName(name: "Next step") { ... on ProjectV2ItemFieldTextValue { text } }
            }
          } } }
        }
      GRAPHQL
      page = graphql(query, id: id, after: cursor).dig('data', 'node', 'items')
      found.concat(page.fetch('nodes').select { |node| !node['isArchived'] && node.dig('content', 'title') == BoxWeaveBoardPolicy::CI_TITLE })
      return found unless page.dig('pageInfo', 'hasNextPage')

      next_cursor = page.dig('pageInfo', 'endCursor')
      raise Error, 'incomplete draft pagination' if next_cursor.nil? || next_cursor == cursor

      cursor = next_cursor
    end
    raise Error, 'draft inventory exceeds bound'
  end

  private

  # Add required options but never rename/delete existing options or clear
  # their IDs. An existing unrelated custom column remains exactly as placed.
  def ensure_columns
    status = field(STATUS_FIELD)
    existing = status.fetch('options')
    missing = COLUMNS.keys.reject { |key| existing.any? { |option| option['name'] == column_name(key) } }
    return if missing.empty?

    options = existing.map { |entry| { id: entry.fetch('id'), name: entry.fetch('name'),
                                      color: entry.fetch('color'), description: entry['description'].to_s } }
    options += missing.map { |key| { name: column_name(key), color: COLORS.fetch(key), description: DESCRIPTIONS.fetch(key) } }
    graphql('mutation($input: UpdateProjectV2FieldInput!) { updateProjectV2Field(input: $input) { clientMutationId } }',
            input: { fieldId: status.fetch('id'), singleSelectOptions: options })
    reload
    'missing columns added (existing IDs retained)'
  end
end

class BoxWeaveBoardSweep < BoardSweep
  def initialize(environment = ENV)
    @environment = environment
    @repository = 'vanishs/boxweave'
    @maintainer = 'vanishs'
    @pull_request_policy = { 'reviews' => 'off' }
    @board = BoxWeaveProjectBoard.new({ 'project' => environment.fetch('BOXWEAVE_TRIAGE_PROJECT_URL'),
                                       'archive_after_days' => 7 }, token: environment.fetch('TRIAGE_PROJECT_TOKEN'))
    @changes = 0
    @health = JSON.parse(File.read(environment.fetch('TRIAGE_CI_HEALTH_PATH')))
  end

  private

  # Disable upstream dispatch and both paid and human review mutations.
  # The common assessment scheduler handles decisions; board credentials
  # have no authority to request reviews or dispatch jobs.
  def judge(*) = nil
  def keep_review_request(*) = nil
  def refresh_copilot_review(*) = nil

  def open_query(connection)
    query = super.sub('projectItems(first: 20) {', 'projectItems(first: 20) { pageInfo { hasNextPage }')
                 .sub('... on ProjectV2ItemFieldTextValue { updatedAt }', '... on ProjectV2ItemFieldTextValue { text updatedAt }')
    return query unless connection == 'pullRequests'

    query.sub('isDraft mergeable reviewDecision', 'baseRefName isDraft mergeable reviewDecision')
         .sub('commit { committedDate', 'commit { oid committedDate')
         .sub('contexts(first: 100) { nodes', 'contexts(first: 100) { pageInfo { hasNextPage } nodes')
         .sub('author { login } state body submittedAt commit { oid }', 'author { __typename login } state body submittedAt commit { oid }')
  end

  def board_item(node)
    connection = node.fetch('projectItems')
    raise ProjectBoard::Error, 'incomplete project membership' unless connection.dig('pageInfo', 'hasNextPage') == false

    connection.fetch('nodes').find { |item| item.dig('project', 'id') == @board.id }
  end

  def read_repository(path)
    output, _error, status = Open3.capture3({ 'GH_TOKEN' => @environment.fetch('GH_TOKEN'), 'GITHUB_TOKEN' => nil },
                                           'gh', 'api', path)
    raise ProjectBoard::Error, 'repository read unavailable' unless status.success?

    JSON.parse(output)
  end

  def live_eligible?(node, pull, closed: false)
    number = node.fetch('number')
    return false unless number.is_a?(Integer) && number.between?(1, 2_147_483_647)

    item = read_repository("repos/#{@repository}/#{pull ? 'pulls' : 'issues'}/#{number}")
    login = item.dig('user', 'login')
    return false unless item['number'] == number && item['node_id'] == node['id'] &&
      item.dig('user', 'type') == 'User' && login.is_a?(String) && login.downcase == node.dig('author', 'login').to_s.downcase &&
      login.downcase != 'vanishs' && !login.downcase.end_with?('[bot]') &&
      item['state'] == (closed ? 'closed' : 'open')

    return !item['pull_request'] unless pull

    item.dig('base', 'repo', 'id') == 1_428_014_084 && item.dig('base', 'ref') == 'v1' &&
      (closed || (item['draft'] == false && item.dig('head', 'sha') == node['headRefOid']))
  end

  def unchanged_managed?(item)
    current = @board.card_snapshot(item.fetch('id'))
    BoxWeaveBoardPolicy.managed?(current) &&
      %w[id isArchived status next].all? { |key| current[key] == item[key] }
  end

  def signoff_ready?(node)
    commit = node.dig('commits', 'nodes', 0, 'commit') || {}
    rollup = commit['statusCheckRollup']
    checks = rollup&.dig('contexts', 'nodes')
    node['mergeable'] == 'MERGEABLE' && node['reviewDecision'] == 'APPROVED' &&
      commit['oid'] == node['headRefOid'] && rollup && rollup['state'] == 'SUCCESS' &&
      rollup.dig('contexts', 'pageInfo', 'hasNextPage') == false &&
      checks.is_a?(Array) && !checks.empty? &&
      checks.all? { |check| (check['conclusion'] || check['state']) == 'SUCCESS' } &&
      node.dig('reviews', 'nodes').to_a.any? { |review|
        review['state'] == 'APPROVED' && review.dig('author', '__typename') == 'User' &&
          review.dig('commit', 'oid') == node['headRefOid'] }
  end

  def sweep(connection, node)
    pull = connection == 'pullRequests'
    return unless BoxWeaveBoardPolicy.eligible?(node, pull)

    item = board_item(node)
    # Existing manual/unmarked cards (even in a CT column) are not adopted.
    return if item && !BoxWeaveBoardPolicy.managed?(item)
    if pull
      commit = node.dig('commits', 'nodes', 0, 'commit') || {}
      rollup = commit['statusCheckRollup']
      # Upstream considers nil green. Only explicit complete current-head
      # checks and a human approval can produce Sign off.
      known = commit['oid'] == node['headRefOid'] && rollup &&
        rollup.dig('contexts', 'pageInfo', 'hasNextPage') == false &&
        rollup.dig('contexts', 'nodes').is_a?(Array) && rollup.dig('contexts', 'nodes').any?
      green = known && rollup['state'] == 'SUCCESS' &&
        rollup.dig('contexts', 'nodes').all? { |check| %w[SUCCESS].include?(check['conclusion'] || check['state']) }
      unless green
        node = Marshal.load(Marshal.dump(node))
        node['commits'] = { 'nodes' => [{ 'commit' => { 'statusCheckRollup' => { 'state' => known && %w[FAILURE ERROR].include?(rollup['state']) ? 'FAILURE' : 'PENDING' } } }] }
      end
      # Bot approval or an unavailable review is never sufficient for Sign off.
      unless node['reviewDecision'] == 'APPROVED' && node.dig('reviews', 'nodes').to_a.any? { |review|
        review['state'] == 'APPROVED' && review.dig('author', '__typename') == 'User' &&
          review.dig('commit', 'oid') == node['headRefOid'] }
        node = Marshal.load(Marshal.dump(node))
        node['reviewDecision'] = nil if node['reviewDecision'] == 'APPROVED'
        node['reviews'] = { 'nodes' => node.dig('reviews', 'nodes').to_a.reject { |review| review['state'] == 'APPROVED' } }
      end
    end
    super
  end

  def move(node, item, current, column, pull)
    return unless column && @changes < MAX_CHANGES
    return if pull && column == 'sign_off' && !signoff_ready?(node)
    return unless live_eligible?(node, pull)
    return if item && !unchanged_managed?(item)

    report("##{node.fetch('number')}: #{current || 'new'} -> #{@board.column_name(column)}")
    @changes += 1
    return if dry_run?

    target = item.nil? || item['isArchived'] ? @board.add(node.fetch('id')) : item
    # If add found an existing placed card, preserve it rather than adopt it.
    return if item.nil? && target.dig('status', 'name')

    @board.set_column(target.fetch('id'), column)
    @board.set_priority(target.fetch('id'), BoardRules.bug?(node) ? 'high' : 'normal') if item.nil?
    reason = if pull && column == 'sign_off'
               'Human approval and observed checks: verify required merge conditions'
             else
               BoardRules.reason(node, column, pull: pull) || 'Review the current report'
             end
    @board.set_next_step(target.fetch('id'), BoxWeaveBoardPolicy::PREFIX + reason[0, 140])
  end

  def dismiss(node, item)
    return unless @changes < MAX_CHANGES && BoxWeaveBoardPolicy.managed?(item) &&
      live_eligible?(node, node.key?('headRefOid')) && unchanged_managed?(item)

    @changes += 1 unless item['isArchived']
    super
  end

  def finish_work
    owner, name = @repository.split('/', 2)
    card = 'nodes { id number author { __typename login } projectItems(first: 20, includeArchived: false) { pageInfo { hasNextPage } nodes { id isArchived project { id } status: fieldValueByName(name: "Status") { ... on ProjectV2ItemFieldSingleSelectValue { name updatedAt } } next: fieldValueByName(name: "Next step") { ... on ProjectV2ItemFieldTextValue { text updatedAt } } } } }'
    query = <<~GRAPHQL
      query($owner: String!, $name: String!) {
        repository(owner: $owner, name: $name) {
          issues(states: CLOSED, last: 100, orderBy: { field: UPDATED_AT, direction: ASC }) { #{card} }
          pullRequests(states: [CLOSED, MERGED], last: 100, orderBy: { field: UPDATED_AT, direction: ASC }) { #{card} }
        }
      }
    GRAPHQL
    repository = @board.graphql(query, owner: owner, name: name).fetch('data').fetch('repository')
    cutoff = (Time.now.utc - (@board.archive_after * 86_400)).iso8601
    %w[issues pullRequests].each do |connection|
      repository.fetch(connection).fetch('nodes').each do |node|
        next unless @changes < MAX_CHANGES && BoxWeaveBoardPolicy.author?(node)

        item = board_item(node)
        next unless BoxWeaveBoardPolicy.managed?(item)
        next unless live_eligible?(node, connection == 'pullRequests', closed: true) && unchanged_managed?(item)

        status = item.fetch('status')
        if @board.column_key(status['name']) != 'done'
          report("##{node.fetch('number')}: finished -> Done")
          @changes += 1
          unless dry_run?
            @board.set_column(item.fetch('id'), 'done')
            @board.set_next_step(item.fetch('id'), 'CT: Finished; retained for seven days')
          end
        elsif status['updatedAt'].to_s <= cutoff
          report("##{node.fetch('number')}: archive finished managed card")
          @changes += 1
          @board.archive(item.fetch('id')) unless dry_run?
        end
      end
    end
  end

  def watch_default_branch
    return unless @health['schema'] == 1 && %w[failed green].include?(@health['state'])
    head = @health['head']
    return unless head.is_a?(String) && /\A[0-9a-f]{40}\z/.match?(head) &&
      read_repository("repos/#{@repository}/branches/v1").dig('commit', 'sha') == head

    candidates = @board.managed_drafts
    raise ProjectBoard::Error, 'duplicate CI cards require review' if candidates.length > 1
    card = candidates.first
    if card && card.dig('content', 'body') != BoxWeaveBoardPolicy::CI_BODY
      raise ProjectBoard::Error, 'CI title reserved by a manual card'
    end
    if @health['state'] == 'failed'
      if card.nil?
        report('CT CI: create one urgent maintenance card')
        unless dry_run?
          @board.add_draft(BoxWeaveBoardPolicy::CI_TITLE, body: BoxWeaveBoardPolicy::CI_BODY,
                           column: 'do', priority: 'urgent', next_step: 'CT: Inspect the current v1 core Quality Gate')
        end
      else
        report('CT CI: existing maintenance card retained')
        # Repair missing fields after an interrupted creation, without
        # replacing existing human-selected values.
        unless dry_run?
          @board.set_column(card.fetch('id'), 'do') if card.dig('status', 'name').to_s.empty?
          @board.set_priority(card.fetch('id'), 'urgent') if card.dig('priority', 'name').to_s.empty?
          @board.set_next_step(card.fetch('id'), 'CT: Inspect the current v1 core Quality Gate') if card.dig('next', 'text').to_s.empty?
        end
      end
    elsif card
      # A human who moved the reserved draft out of Do, changed its
      # priority, or replaced its next step has taken ownership.
      return if card.dig('status', 'name').to_s != '' && card.dig('status', 'name') != @board.column_name('do')
      return if card.dig('priority', 'name').to_s != '' && card.dig('priority', 'name') != 'Urgent'
      next_step = card.dig('next', 'text').to_s
      return if !next_step.empty? && next_step != 'CT: Inspect the current v1 core Quality Gate'

      fresh = fresh_ci_health
      return unless fresh['state'] == 'green' && fresh['head'] == head && fresh['run_id'] == @health['run_id']
      return unless @board.managed_drafts == [card]

      report('CT CI: current exact push passed; archive maintenance card')
      @board.archive(card.fetch('id')) unless dry_run?
    end
  end

  def fresh_ci_health
    script = 'import sys,json; sys.path.insert(0,".github/triage"); from ci_health import observe; print(json.dumps(observe()))'
    output, _error, status = Open3.capture3({ 'GH_TOKEN' => @environment.fetch('GH_TOKEN'), 'TRIAGE_PROJECT_TOKEN' => nil },
                                           'timeout', '45s', 'python3', '-c', script)
    status.success? ? JSON.parse(output) : {}
  rescue JSON::ParserError, SystemCallError
    {}
  end
end
