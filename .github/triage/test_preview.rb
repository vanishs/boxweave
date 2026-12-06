# frozen_string_literal: true

require_relative 'run_preview'

# Exercise the wrapper without network, credentials, gems or Copilot.
class FakeAssessment
  prepend NativeAutoSingleAttempt
  attr_reader :calls

  def initialize(result)
    @result = result
    @calls = 0
  end

  def invoke
    ask_model('fixture') || ask_again('fixture', 7)
  end

  private

  def ask_copilot(_prompt)
    @calls += 1
    @result
  end

  def ask_model(_prompt)
    raise 'upstream retry/fallback used'
  end

  def ask_again(_prompt, _bytes)
    raise 'upstream second assessment used'
  end
end

[ nil, '{"decision":"silent"}' ].each do |result|
  assessment = FakeAssessment.new(result)
  raise 'unexpected result' unless assessment.invoke == result
  raise 'unexpected retry' unless assessment.calls == 1
end
puts 'Native Auto single-attempt regression PASS'
