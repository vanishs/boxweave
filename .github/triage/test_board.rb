# frozen_string_literal: true

require_relative 'board_runtime'
require File.join(File.expand_path(ARGV.fetch(0)), 'lib', 'board_sweep')
require_relative 'board_adapter'

def assert(condition, message)
  raise message unless condition
end

AUTHOR = { 'author' => { 'login' => 'external', '__typename' => 'User' } }.freeze
assert(BoxWeaveBoardPolicy.author?(AUTHOR), 'external author rejected')
%w[vanishs VANISHS robot[bot]].each do |login|
  assert(!BoxWeaveBoardPolicy.author?('author' => { 'login' => login, '__typename' => 'User' }), 'excluded author')
end
assert(!BoxWeaveBoardPolicy.author?('author' => { 'login' => 'robot', '__typename' => 'Bot' }), 'bot author')
assert(!BoxWeaveBoardPolicy.managed?('status' => { 'updatedAt' => '2' }, 'next' => { 'text' => 'CT: x', 'updatedAt' => '1' }), 'manual move overwritten')
assert(BoxWeaveBoardPolicy.managed?('status' => { 'updatedAt' => '1' }, 'next' => { 'text' => 'CT: x', 'updatedAt' => '2' }), 'managed card not recognized')

class BoardProbe
  attr_accessor :cards
  attr_reader :writes
  def initialize
    @cards = []
    @writes = []
  end
  def managed_drafts = @cards
  def add_draft(title, **fields)
    @writes << ['add', title, fields]
    @cards << { 'id' => 'CI_fixture', 'content' => { 'title' => title, 'body' => fields[:body] } }
  end
  def archive(id)
    @writes << ['archive', id]
    @cards.clear
  end
end

class SweepProbe < BoxWeaveBoardSweep
  attr_accessor :health, :head
  attr_reader :board
  def initialize(dry = false)
    @environment = { 'TRIAGE_DRY_RUN' => dry ? 'true' : 'false' }
    @repository = 'vanishs/boxweave'
    @board = BoardProbe.new
    @head = 'a' * 40
    @health = { 'schema' => 1, 'state' => 'failed', 'head' => @head }
  end
  def watch(state)
    @health['state'] = state
    watch_default_branch
  end
  def no_review
    judge({}, nil)
    refresh_copilot_review({})
    keep_review_request({}, 'do')
  end
  private
  def read_repository(_path) = { 'commit' => { 'sha' => @head } }
  def report(_message); end
end
sweep = SweepProbe.new
sweep.no_review
sweep.watch('failed')
sweep.watch('failed')
assert(sweep.board.writes.length == 1, 'duplicated CI card')
sweep.watch('pending')
sweep.watch('unknown')
assert(sweep.board.writes.length == 1, 'unsettled CI archived')
sweep.head = 'b' * 40
sweep.watch('green')
assert(sweep.board.writes.length == 1, 'stale recovery archived')
sweep.head = 'a' * 40
sweep.watch('green')
assert(sweep.board.writes.map(&:first) == %w[add archive], 'confirmed recovery did not archive')
dry = SweepProbe.new(true)
dry.watch('failed')
assert(dry.board.writes.empty?, 'dry run wrote a card')
sweep.board.cards = [{ 'id' => 'manual', 'content' => { 'title' => BoxWeaveBoardPolicy::CI_TITLE, 'body' => 'manual' } }]
begin
  sweep.watch('failed')
  raise 'manual draft overwritten'
rescue ProjectBoard::Error
  assert(sweep.board.writes.length == 2, 'manual draft changed')
end
puts 'P3 board ownership, model-free CI lifecycle and dry-run fixtures PASS'
