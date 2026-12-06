# frozen_string_literal: true

require 'json'
require 'digest'
require_relative 'state_adapter'

# The engine makes the decision and defines the mutations; the wrapper collects
# them before any write and applies only a narrow, deterministic allowlist.
module BoxWeavePublication
  class Error < StandardError; end

  module_function

  def copy(value)
    JSON.parse(JSON.generate(value))
  end

  def canonical(value)
    case value
    when Hash then value.keys.sort.to_h { |key| [key, canonical(value[key])] }
    when Array then value.map { |entry| canonical(entry) }
    else value
    end
  end

  def digest(value)
    Digest::SHA256.hexdigest(JSON.generate(canonical(value)))
  end

  def effect_id(work, kind, discriminator)
    Digest::SHA256.hexdigest(JSON.generate([2, work, kind, discriminator]))
  end

  def projection(item)
    data = copy(item)
    labels = data.dig('labels', 'nodes')
    labels.sort_by! { |label| label.fetch('name') } if labels
    data.dig('comments', 'pageInfo')&.delete('startCursor')
    canonical(data)
  end

  def assert_target!(item, kind, number, allow_closed: false)
    author = item['author'] || {}
    login = author['login']
    unless %w[issue discussion pull_request].include?(kind) && item['number'] == number && item['id'].is_a?(String) &&
           !item['id'].empty? && author['__typename'] == 'User' && login.is_a?(String) &&
           !login.empty? && login.downcase != 'vanishs' && !login.downcase.end_with?('[bot]') &&
           (allow_closed || item['closed'] == false) &&
           (kind != 'pull_request' || (item['closed'] == false && item['isDraft'] == false &&
            item['baseRefName'] == 'v1' && item['headRefOid'].is_a?(String) &&
            /\A[0-9a-f]{40}\z/.match?(item['headRefOid'])))
      raise Error, 'publication target is not eligible'
    end
  end

  def restrict_closure!(decision, item, state, ledger, kind, number)
    # No discussion conversion/closure, PR closure or unsupported scope
    # closure. An older duplicate, released fix, or reporter-resolved issue
    # is eligible only with an explanation and intact human history.
    decision['move_to_issue'] = false if decision.key?('move_to_issue')
    decision['close_pull_request'] = false if decision.key?('close_pull_request')
    comments = item.fetch('comments').fetch('nodes')
    human_intervened = %w[OWNER MEMBER COLLABORATOR].include?(item['authorAssociation']) ||
      comments.any? { |comment| %w[OWNER MEMBER COLLABORATOR].include?(comment['authorAssociation']) } ||
      state['maintainer_replied']
    safe = kind == 'issue' && !human_intervened && !state['history_incomplete'] &&
      item.dig('comments', 'pageInfo', 'hasPreviousPage') != true &&
      item.dig('reopenHistory', 'nodes') == [] && item['stateReason'] != 'REOPENED' &&
      decision['comment'].is_a?(String) && !decision['comment'].strip.empty?
    related = decision['related_issue']
    record = ledger.dig('evidence', "issue:#{related}")
    decision['close'] = !!(safe && decision['close'] && decision['relationship'] == 'duplicate' &&
      related.is_a?(Integer) && related.positive? && related < number && record && record['complete'] &&
      record.dig('snapshot', 'node_id').is_a?(String))
    reason = decision['close_as']
    fixed = decision.fetch('sources', []).any? do |source|
      source.start_with?('release:') &&
        (release = ledger.dig('evidence', source, 'snapshot')) &&
        release['draft'] == false && release['prerelease'] == false &&
        release['published_at'].is_a?(String) && !release['published_at'].empty?
    end
    last_human = comments.reverse.find { |comment| comment.dig('author', '__typename') == 'User' }
    resolved = last_human && last_human.dig('author', 'login') == item.dig('author', 'login') &&
      last_human['body'].is_a?(String) && !last_human['body'].strip.empty? &&
      !last_human['body'].strip.start_with?('/')
    decision['close_issue'] = !!(safe && decision['close_issue'] &&
      ((reason == 'fixed' && fixed) || (reason == 'resolved' && resolved)))
    decision
  end

  def restrict_release!(decision, receipt, ledger)
    return decision unless receipt['purpose'] == 'release'

    id = receipt.fetch('context_id')
    snapshot = ledger.dig('evidence', "release:#{id}", 'snapshot')
    backed = decision.fetch('sources', []).include?("release:#{id}") && snapshot &&
      snapshot['id'] == id && snapshot['draft'] == false && snapshot['prerelease'] == false
    decision['close'] = false
    decision['close_issue'] = !!(decision['close_issue'] && decision['close_as'] == 'fixed' && backed)
    decision['labels'] = []
    decision['remove_labels'] = []
    unless backed
      decision['comment'] = nil
      decision['reply'] = nil
    end
    decision
  end

  def verified_fixed_release?(decision, ledger, verify:)
    decision.fetch('sources', []).any? do |reference|
      next false unless reference.match?(/\Arelease:[1-9][0-9]*\z/)
      row = ledger.dig('evidence', reference, 'snapshot')
      next false unless row && row['body'].is_a?(String)
      checked = verify.call(reference.delete_prefix('release:'))
      checked && checked['id'] == row['id'] && checked['tag'] == row['tag_name'] &&
        checked['published_at'] == row['published_at'] &&
        checked['notes_sha256'] == Digest::SHA256.hexdigest(row['body'])
    end
  end

  def read_verified_release(id)
    script = File.join(__dir__, 'stable_release.py')
    output, _error, status = Open3.capture3('timeout', '45s', 'python3', script, id)
    status.success? ? JSON.parse(output) : nil
  rescue JSON::ParserError, SystemCallError
    nil
  end

  def make_effect(operation, input, item, labels, work)
    input = copy(input)
    target = item.fetch('id')
    case operation
    when 'addLabelsToLabelable', 'removeLabelsFromLabelable'
      raise Error, 'invalid label target' unless input.keys.sort == %w[labelIds labelableId].sort &&
        input['labelableId'] == target && input['labelIds'].is_a?(Array) && input['labelIds'].any?
      names = input['labelIds'].map do |id|
        labels.find { |label| label['id'] == id }&.fetch('name') || raise(Error, 'unapproved label ID')
      end.uniq.sort
      raise Error, 'duplicate label IDs' unless names.length == input['labelIds'].length
      { 'id' => effect_id(work, 'label', "#{operation}:#{names.join(',')}"), 'operation' => operation,
        'input' => input, 'names' => names }
    when 'addComment', 'addDiscussionComment'
      field = operation == 'addComment' ? 'subjectId' : 'discussionId'
      allowed = operation == 'addComment' ? %w[subjectId body] : %w[discussionId body replyToId]
      raise Error, 'invalid comment target' unless (input.keys - allowed).empty? && input[field] == target &&
        input['replyToId'] == item['reply_to'] && input['body'].is_a?(String) &&
        !input['body'].include?('boxweave-ct-effect:')
      id = effect_id(work, 'comment', 'reply')
      input['body'] += "\n\n<!-- boxweave-ct-effect:#{id} -->"
      { 'id' => id, 'operation' => operation, 'input' => input }
    when 'closeIssue'
      raise Error, 'invalid closure target/reason' unless input['issueId'] == target &&
        %w[COMPLETED DUPLICATE].include?(input['stateReason']) &&
        (input.keys - %w[issueId stateReason duplicateIssueId]).empty? &&
        (input['stateReason'] == 'DUPLICATE' ? input['duplicateIssueId'].is_a?(String) : !input.key?('duplicateIssueId'))
      { 'id' => effect_id(work, 'close', input['stateReason']), 'operation' => operation, 'input' => input }
    when 'addReaction'
      nil # Reactions are not needed for safe triage.
    else
      raise Error, 'operation not approved for publication'
    end
  end

  def validate_plan!(plan)
    item = plan.fetch('item')
    kind, number, work = plan.values_at('kind', 'number', 'work_sha256')
    assert_target!(item, kind, number)
    raise Error, 'invalid work identity' unless work.is_a?(String) && /\A[0-9a-f]{64}\z/.match?(work)

    labels = plan.fetch('labels')
    effects = plan.fetch('effects')
    raise Error, 'invalid effect inventory' unless effects.is_a?(Array) && effects.length <= 8 &&
      effects.map { |effect| effect.fetch('id') }.uniq.length == effects.length
    allowed = case kind
              when 'issue' then %w[addLabelsToLabelable removeLabelsFromLabelable addComment closeIssue]
              when 'pull_request' then %w[addLabelsToLabelable removeLabelsFromLabelable addComment]
              else %w[addDiscussionComment]
              end
    effects.each do |effect|
      operation = effect.fetch('operation')
      raise Error, 'unapproved publication operation' unless allowed.include?(operation)

      input = copy(effect.fetch('input'))
      if %w[addComment addDiscussionComment].include?(operation)
        marker = "\n\n<!-- boxweave-ct-effect:#{effect.fetch('id')} -->"
        raise Error, 'missing final effect marker' unless input.fetch('body').end_with?(marker)

        input['body'] = input['body'].delete_suffix(marker)
      end
      raise Error, 'publication effect identity mismatch' unless make_effect(operation, input, item, labels, work) == effect
    end
  end

  def public_effect(effect)
    result = copy(effect)
    body = result.fetch('input').delete('body')
    result['body_sha256'] = Digest::SHA256.hexdigest(body) if body
    result
  end

  # A mutation may succeed even if the HTTP response is lost. Read back the
  # exact intended effect before doing anything else; never blindly resend.
  class Runner
    attr_reader :completed, :recovered

    def initialize(plan, read:, send:, evidence:)
      @plan, @read, @send, @evidence = plan, read, send, evidence
      @expected = BoxWeavePublication.copy(plan.fetch('item'))
      @completed = []
      @recovered = []
    end

    def execute
      BoxWeavePublication.validate_plan!(@plan)
      @plan.fetch('effects').each do |effect|
        current = @read.call
        BoxWeavePublication.assert_target!(current, @plan.fetch('kind'), @plan.fetch('number'))
        raise Error, 'report changed before publication effect' unless same?(current, @expected)

        operation = effect.fetch('operation')
        if operation == 'closeIssue'
          raise Error, 'closure lacks verified public explanation' unless @completed.any? { |entry| entry['operation'] == 'addComment' }
        end
        @evidence.call
        if %w[addLabelsToLabelable removeLabelsFromLabelable].include?(operation) &&
           same?(current, expected_after(effect, current))
          @completed << { 'id' => effect.fetch('id'), 'operation' => operation, 'disposition' => 'already_present' }
          next
        end
        lost_response = false
        begin
          @send.call(operation, effect.fetch('input'))
        rescue RuntimeError
          lost_response = true
        end
        after = @read.call
        expected = expected_after(effect, after)
        raise Error, 'publication effect not confirmed; do not retry blindly' unless expected && same?(after, expected)

        @expected = BoxWeavePublication.copy(after)
        witness = { 'id' => effect.fetch('id'), 'operation' => operation,
                    'disposition' => lost_response ? 'response_lost' : 'confirmed' }
        @completed << witness
        @recovered << effect.fetch('id') if lost_response
      end
      # A silent or mute decision still needs a current report/evidence check.
      if @plan.fetch('effects').empty?
        current = @read.call
        BoxWeavePublication.assert_target!(current, @plan.fetch('kind'), @plan.fetch('number'))
        raise Error, 'report changed before silent decision' unless same?(current, @expected)

        @evidence.call
      end
      true
    end

    private

    def same?(left, right)
      BoxWeavePublication.projection(left) == BoxWeavePublication.projection(right)
    end

    def expected_after(effect, after)
      expected = BoxWeavePublication.copy(@expected)
      input = effect.fetch('input')
      case effect.fetch('operation')
      when 'addLabelsToLabelable', 'removeLabelsFromLabelable'
        names = expected.fetch('labels').fetch('nodes').map { |label| label.fetch('name') }
        names = effect['operation'] == 'addLabelsToLabelable' ? names | effect.fetch('names') : names - effect.fetch('names')
        expected['labels']['nodes'] = names.sort.map { |name| { 'name' => name } }
      when 'addComment', 'addDiscussionComment'
        nodes = after.fetch('comments').fetch('nodes')
        matching = nodes.select do |comment|
          BoxWeaveState.genuine_reply?(comment) && comment['body'] == input.fetch('body')
        end
        return nil unless matching.length == 1 && !expected.fetch('comments').fetch('nodes').any? { |comment| comment['id'] == matching.first['id'] }

        expected['comments']['nodes'] << matching.first
      when 'closeIssue'
        expected['closed'] = true
        expected['stateReason'] = input.fetch('stateReason')
      else
        return nil
      end
      expected
    end
  end
end

module BoxWeaveCapture
  private

  def verify_evidence(decision)
    super
    return unless @environment['TRIAGE_MODE'] == 'apply' && @environment['TRIAGE_CAPTURE_PLAN'] == 'true'

    snapshot = JSON.parse(File.read(@environment.fetch('TRIAGE_PREPARED_PATH')))
    item, labels = snapshot.fetch('report')
    BoxWeavePublication.assert_target!(item, @kind, @number)
    receipt = JSON.parse(File.read(@environment.fetch('TRIAGE_ATTEMPT_PATH')))
    work = receipt.fetch('work_sha256')
    unless receipt['mode'] == 'apply' && receipt['kind'] == @kind && receipt['number'] == @number &&
           receipt['run_id'] == Integer(@environment.fetch('GITHUB_RUN_ID')) && /\A[0-9a-f]{64}\z/.match?(work)
      raise BoxWeavePublication::Error, 'reservation does not authorize this decision'
    end
    BoxWeavePublication.restrict_closure!(decision, item, @state.data, @tool_ledger, @kind, @number)
    BoxWeavePublication.restrict_release!(decision, receipt, @tool_ledger)
    if decision['close_issue'] && decision['close_as'] == 'fixed' &&
       !BoxWeavePublication.verified_fixed_release?(decision, @tool_ledger, verify: BoxWeavePublication.method(:read_verified_release))
      decision['close_issue'] = false
      report('CT fixed closure left for maintainer: durable stable evidence not established.')
    end
    # The upstream reply cap is comment-event-only; the scheduled/backfill
    # path must not ask an unlimited chain of questions on the same thread.
    if replies_since_maintainer(item) >= IssueAssessment::MAX_REPLIES
      decision.merge!('comment' => nil, 'reply' => nil, 'close' => false, 'close_issue' => false)
    end
    raise BoxWeavePublication::Error, 'unexpected board or move path' if board? || move?

    @boxweave_collect = []
    @boxweave_item, @boxweave_labels, @boxweave_work = item, labels, work
    publish(item, labels, decision) unless decision['mute'] || quiet?
    effects = @boxweave_collect
    # Plan the explanation before allowing closure, even if upstream removed
    # a repeated reply or chose an unsupported operation.
    if effects.any? { |effect| effect['operation'] == 'closeIssue' } &&
       !effects.any? { |effect| effect['operation'] == 'addComment' }
      raise BoxWeavePublication::Error, 'closure plan has no explanation'
    end
    plan = { 'schema' => 1, 'kind' => @kind, 'number' => @number, 'work_sha256' => work,
             'run_id' => receipt['run_id'], 'item' => item, 'labels' => labels,
             'decision' => decision, 'ledger' => @tool_ledger, 'effects' => effects }
    BoxWeavePublication.validate_plan!(plan)
    File.write(@environment.fetch('TRIAGE_PLAN_PATH'), JSON.generate(plan), perm: 0o600)
    metadata = { 'schema' => 1, 'kind' => @kind, 'number' => @number, 'work_sha256' => work,
                 'run_id' => receipt['run_id'], 'plan_sha256' => BoxWeavePublication.digest(plan),
                 'effects' => effects.map { |effect| BoxWeavePublication.public_effect(effect) } }
    File.write(@environment.fetch('TRIAGE_PLAN_WITNESS_PATH'), JSON.generate(metadata) + "\n", perm: 0o600)
    @boxweave_collect = nil
  ensure
    @boxweave_collect = nil
  end

  def report(message)
    if @environment['TRIAGE_MODE'] == 'apply'
      # Validated raw replies belong in the encrypted handoff, not the
      # public Actions summary. The preview lane still shows its draft.
      text = message.to_s
      if text.include?('Generated by [Copilot Triage](') ||
         (text.start_with?('{') && text.include?('"labels"') && text.include?('"comment"'))
        return super('CT decision captured; see sanitized outcome and intent witnesses.')
      end
    end
    super
  end

  def mutate(operation, token: nil, **input)
    raise BoxWeavePublication::Error, 'model phase cannot mutate GitHub' unless @boxweave_collect && token.nil?

    effect = BoxWeavePublication.make_effect(operation, input, @boxweave_item, @boxweave_labels, @boxweave_work)
    @boxweave_collect << effect if effect
    {}
  end
end
