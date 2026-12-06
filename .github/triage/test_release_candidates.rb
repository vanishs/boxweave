# frozen_string_literal: true

require_relative 'release_candidates'
require_relative 'publication'

class CandidateProbe < BoxWeaveReleasedFixes
  def initialize
    super({ 'id' => 9, 'tag' => 'v1.1.0', 'source' => 'b' * 40,
            'base_source' => 'a' * 40, 'published_at' => '2026-12-06T00:00:00Z',
            'notes_sha256' => Digest::SHA256.hexdigest('Fixes #42 and #99') },
          [42, 43], { 'GITHUB_REPOSITORY' => 'vanishs/boxweave' })
  end

  private

  def api(path)
    return { 'id' => 9, 'tag_name' => 'v1.1.0', 'draft' => false, 'prerelease' => false,
             'published_at' => '2026-12-06T00:00:00Z', 'body' => 'Fixes #42 and #99' } if path.end_with?('/releases/9')
    raise 'unexpected API'
  end

  def merged_pulls(_release)
    [{ 'number' => 55, 'merged' => true, 'body' => 'Fixes #43',
       'closingIssuesReferences' => { 'nodes' => [{ 'number' => 43 }] } }]
  end
end

raise 'release candidate filtering/order changed' unless CandidateProbe.new.selected.map { |row| row[:number] } == [43, 42]
decision = { 'sources' => ['release:8'], 'close' => true, 'close_issue' => true, 'close_as' => 'fixed',
             'comment' => 'Wrong release', 'labels' => ['bug'] }
receipt = { 'purpose' => 'release', 'context_id' => 9 }
BoxWeavePublication.restrict_release!(decision, receipt, {})
raise 'unverified release effect permitted' if decision['close'] || decision['close_issue'] || decision['comment'] || !decision['labels'].empty?
decision = { 'sources' => ['release:9'], 'close_issue' => true, 'close_as' => 'fixed', 'comment' => 'Verified' }
ledger = { 'evidence' => { 'release:9' => { 'snapshot' => { 'id' => 9, 'draft' => false, 'prerelease' => false } } } }
BoxWeavePublication.restrict_release!(decision, receipt, ledger)
raise 'verified release closure suppressed' unless decision['close_issue']
puts 'P4 pinned release candidate and release-specific effect policy PASS'
