# frozen_string_literal: true

require 'json'
require 'digest'
require File.join(File.expand_path(ARGV.fetch(0)), 'lib', 'released_fixes')

# Keep upstream candidate strength / merged-PR and notes discovery. Filter the
# complete external open inventory before selection; do not use its ten-item
# truncation or trust footer text as settlement. The shared receipt gate
# handles all outcomes including silent decisions.
class BoxWeaveReleasedFixes < ReleasedFixes
  def initialize(verified, numbers, environment = ENV)
    @verified = verified
    @eligible_numbers = numbers
    super(environment.to_h.merge('TRIAGE_RELEASE' => verified.fetch('tag')))
  end

  def selected
    release = api("repos/#{@repository}/releases/#{@verified.fetch('id')}")
    raise IOError, 'verified release changed during discovery' unless release['id'] == @verified['id'] &&
      release['tag_name'] == @tag && release['draft'] == false && release['prerelease'] == false &&
      release['published_at'] == @verified['published_at'] &&
      Digest::SHA256.hexdigest(release.fetch('body')) == @verified.fetch('notes_sha256')

    candidates(release)
  end

  private

  def previous_stable(_release)
    # Use the exact transaction's baseline, not a best guess from 50 releases.
    { 'tag_name' => @verified.fetch('base_source') }
  end

  def commits(_base)
    # Compare immutable source IDs; fail explicitly on a truncated delta.
    range = "#{@verified.fetch('base_source')}...#{@verified.fetch('source')}"
    shas = []
    total = nil
    COMPARE_PAGES.times do |index|
      response = api("repos/#{@repository}/compare/#{range}?per_page=100&page=#{index + 1}")
      total ||= response.fetch('total_commits')
      raise IOError, 'release comparison exceeds bound' unless total.is_a?(Integer) && total.between?(0, COMPARE_PAGES * 100)
      raise IOError, 'release comparison changed' unless response['total_commits'] == total

      batch = response.fetch('commits')
      raise IOError, 'invalid comparison page' unless batch.is_a?(Array) && batch.length <= 100

      shas.concat(batch.map { |commit| commit.fetch('sha') })
      raise IOError, 'invalid comparison SHA' unless shas.all? { |sha| /\A[0-9a-f]{40}\z/.match?(sha) }
      return shas if shas.uniq.length == total && shas.length == total
      break if batch.length < 100
    end
    raise IOError, 'incomplete release comparison'
  end

  def open_issues(numbers)
    selected = @eligible_numbers.nil? ? numbers : numbers & @eligible_numbers
    selected.map { |number| { 'number' => number, 'state' => 'OPEN' } }
  end

  def settled?(_issue, _published) = false

  def report(_message); end
end

if $PROGRAM_NAME == __FILE__
  data = JSON.parse(STDIN.read)
  result = BoxWeaveReleasedFixes.new(data.fetch('release'), data.fetch('numbers')).selected
  puts JSON.generate(result)
end
