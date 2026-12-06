# frozen_string_literal: true

# Add the actor type to the exact pinned review queries, so no unlisted bot
# can be confused with a human or a supported review bot.
%w[lib/copilot_review.rb lib/bot_reviews.rb].each do |path|
  source = File.read(path)
  marker = 'author { login } state body submittedAt commit { oid }'
  abort "upstream review identity changed: #{path}" unless source.scan(marker).length == 1
  File.write(path, source.sub(marker, 'author { __typename login } state body submittedAt commit { oid }'))
end
