# frozen_string_literal: true

require_relative 'plan_envelope'

secret = Base64.strict_encode64('k' * 32)
aad = 'fixture'
data = BoxWeavePlanEnvelope::PATHS.keys.to_h { |name| [name, { 'fixture' => 'not public plaintext' }] }
sealed = BoxWeavePlanEnvelope.seal(data, secret, aad)
raise 'plaintext in handoff' if sealed.include?('not public plaintext')
raise 'handoff mismatch' unless BoxWeavePlanEnvelope.open(sealed, secret, aad) == data
raise 'nonce reused' if BoxWeavePlanEnvelope.seal(data, secret, aad) == sealed
[[sealed, Base64.strict_encode64('x' * 32), aad], [sealed, secret, 'other-run'],
 [sealed.sub(/"tag":"./, '"tag":"!'), secret, aad]].each do |value, key, context|
  begin
    BoxWeavePlanEnvelope.open(value, key, context)
    raise 'unauthenticated handoff accepted'
  rescue OpenSSL::Cipher::CipherError, ArgumentError
    nil
  end
end
puts 'P4.5 authenticated handoff roundtrip, nonce and wrong-key/context/tamper rejection PASS'
