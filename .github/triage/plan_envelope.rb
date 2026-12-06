# frozen_string_literal: true

require 'json'
require 'openssl'
require 'base64'
require 'securerandom'
require 'fileutils'

module BoxWeavePlanEnvelope
  MAX_BYTES = 2 * 1024 * 1024
  NAME = /\Act-envelope-v1-(issue|pull_request|discussion)-([1-9][0-9]*)-([0-9a-f]{64})-([1-9][0-9]*)\z/
  PATHS = {
    'attempt' => 'copilot-triage-receipt/attempt.json',
    'plan' => 'ct-local-plan.json',
    'intent' => 'ct-plan/plan.json',
    'state' => 'ct-state/state.json'
  }.freeze

  module_function

  def key(value)
    decoded = Base64.strict_decode64(value.to_s)
    raise ArgumentError, 'invalid TRIAGE_PLAN_KEY length' unless decoded.bytesize == 32

    decoded
  end

  def identity(name, env)
    match = NAME.match(name.to_s)
    unless match && match[4] == env.fetch('GITHUB_RUN_ID') &&
           env.fetch('GITHUB_RUN_ATTEMPT') == '1' &&
           env.fetch('GITHUB_REPOSITORY') == 'vanishs/boxweave' &&
           env.fetch('GITHUB_REF') == 'refs/heads/v1' &&
           /\A[0-9a-f]{40}\z/.match?(env.fetch('GITHUB_SHA'))
      raise ArgumentError, 'invalid plan handoff identity'
    end
    [env['GITHUB_REPOSITORY'], env['GITHUB_SHA'], name].join(':')
  end

  def seal(data, secret, aad)
    plain = JSON.generate(data)
    raise ArgumentError, 'plan exceeds handoff limit' if plain.bytesize > MAX_BYTES

    cipher = OpenSSL::Cipher.new('aes-256-gcm').encrypt
    cipher.key = key(secret)
    nonce = SecureRandom.random_bytes(12)
    cipher.iv = nonce
    cipher.auth_data = aad
    encrypted = cipher.update(plain) + cipher.final
    JSON.generate('schema' => 1, 'nonce' => Base64.strict_encode64(nonce),
      'tag' => Base64.strict_encode64(cipher.auth_tag), 'ciphertext' => Base64.strict_encode64(encrypted))
  end

  def open(envelope, secret, aad)
    raise ArgumentError, 'oversized encrypted plan' if envelope.bytesize > MAX_BYTES * 2

    value = JSON.parse(envelope)
    raise ArgumentError, 'invalid envelope schema' unless value.keys.sort == %w[ciphertext nonce schema tag] && value['schema'] == 1

    nonce, tag, encrypted = %w[nonce tag ciphertext].map { |field| Base64.strict_decode64(value.fetch(field)) }
    raise ArgumentError, 'invalid envelope bounds' unless nonce.bytesize == 12 && tag.bytesize == 16 && encrypted.bytesize <= MAX_BYTES

    cipher = OpenSSL::Cipher.new('aes-256-gcm').decrypt
    cipher.key = key(secret)
    cipher.iv = nonce
    cipher.auth_tag = tag
    cipher.auth_data = aad
    data = JSON.parse(cipher.update(encrypted) + cipher.final)
    raise ArgumentError, 'invalid handoff inventory' unless data.is_a?(Hash) && data.keys.sort == PATHS.keys.sort

    data
  end

  def run(mode, env = ENV)
    secret = env.fetch('TRIAGE_PLAN_KEY')
    key(secret)
    return if mode == 'check'

    root = env.fetch('RUNNER_TEMP')
    name = env.fetch('TRIAGE_ENVELOPE_NAME')
    aad = identity(name, env)
    match = NAME.match(name)
    path = File.join(root, 'ct-envelope', 'envelope.json')
    if mode == 'seal'
      data = PATHS.transform_values { |file| JSON.parse(File.binread(File.join(root, file), MAX_BYTES + 1)) }
      receipt = data.fetch('attempt')
      unless receipt['kind'] == match[1] && receipt['number'] == Integer(match[2]) &&
             receipt['work_sha256'] == match[3] && receipt['run_id'] == Integer(match[4]) && receipt['mode'] == 'apply'
        raise ArgumentError, 'reservation does not match encrypted handoff'
      end
      FileUtils.mkdir_p(File.dirname(path))
      File.write(path, seal(data, secret, aad), perm: 0o600)
    elsif mode == 'open'
      data = open(File.binread(path, MAX_BYTES * 2 + 1), secret, aad)
      receipt = data.fetch('attempt')
      unless receipt['kind'] == match[1] && receipt['number'] == Integer(match[2]) &&
             receipt['work_sha256'] == match[3] && receipt['run_id'] == Integer(match[4]) && receipt['mode'] == 'apply'
        raise ArgumentError, 'decrypted reservation identity mismatch'
      end
      PATHS.each do |field, file|
        destination = File.join(root, file)
        FileUtils.mkdir_p(File.dirname(destination))
        File.write(destination, JSON.generate(data.fetch(field)), perm: 0o600)
      end
    else
      raise ArgumentError, 'invalid handoff command'
    end
    puts "CT_ENVELOPE=#{mode.upcase} (authenticated local plan)"
  end
end

if $PROGRAM_NAME == __FILE__
  begin
    BoxWeavePlanEnvelope.run(ARGV.fetch(0))
  rescue StandardError
    abort 'CT_ENVELOPE=ERROR (credential, identity or integrity check failed)'
  end
end
