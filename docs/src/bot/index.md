# Discord bot

The bot is the integration layer between Discord messages, the engine, and the database.

## Channel behavior

Every ID in `DISCORD_CHANNEL_IDS` gets independent in-memory match state and chat history.

- Bot messages never attack.
- Bot messages can optionally be included in AI context.
- Normal messages are retained as context but do not reset combos.
- A valid attack starts a match if needed.
- The first player's attack is queued until a second player joins.
- A valid attack from a different player closes the previous player's turn.
- Multiple attacks from the same player are debounced and evaluated together.
- The bot replaces its previous attack notification with the updated combo result.

## Slash commands

| Command | Description |
|---|---|
| `/game stats` | Current match summary |
| `/game players` | Players, HP, KOs, and damage |
| `/game leaderboard` | Current match ranking |
| `/game placements` | Elimination order |
| `/leaderboard` | Cross-match statistic leaderboard |
| `/target` | Change targeting strategy |
| `/admin reset` | Reset this channel's match |
| `/admin status` | Show runtime configuration status |

Admin commands require Discord Manage Server/Administrator permission or membership in `ADMIN_USER_IDS`.

## Notifications

The attack embed shows the combined combo damage, combo multiplier, turn carry bonus, critical multiplier, healing, target HP, and individual scoring dimensions in the footer.

The AI evaluation summary is available through an ephemeral button response. The bot does not publish private model reasoning.

Eliminations and final placements are announced in-channel.

## Permissions

The bot needs message history/content access, send-message/embed permissions, application commands, and permission to manage its own messages so it can replace the prior combo notification.
