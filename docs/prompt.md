[PROMPT AS OF 2024-06-10]

C:\Users\priya\Downloads\bsw-tournament\bsw\BSW Hand Cricket Test Match Discord Bot

This is my discord bot codebase. It has all the tthings that you need to understand the code. THe docs folder has all the documentation of the work done in previous sessions. I'm giving you a list of things that need to be done in the code to ensure it works as per our need.

Work to be done:

Match scoreard send the embed again and discards the previous one when the score changes [should do after every 20 seconds (can be set by owner of bot from config.toml file)]

I want to add a button on my scorecards which will be a link button showing us the match link website. 

Next player command needs to be added in which the captain can put who to send next. doing +np @user and it sends that user next. I also want that lets say if the captain forgets to send the next player and the current batter is out, then the bot should ask the captain to send whom for 20 secongs but if they still dont reply then it automatically send the next player from the list of players in the match.

On resume command, the bot should ask both captains to confirm in order to resume the match. If both captains confirm, the match will resume. If one captain does not confirm, the match will not resume. the timeout will be 2 mins after that it will expire and the host/captain will have to use the resume command again to resume the match. 
resume command can be run by the host/any captain of the match or the owner of the bot. 

I also want a command that when used it shows a player's current match stats (runs, balls, wickets, overs, etc.) and also the overall stats of the player in the tournament if its a tournament match

I also want a command that shows the users last 12 actions basically their timeline of actions in the match same with bowlers and batters so it depends on batter and bowler if the user is a batter then show batting numbers and if bowler then show bowling numbers. The command will be like +timeline @user and it will show the last 12 actions of the user in the match.

Pause can also be used by the host/captain of the match or the owner of the bot. Organisers have that power to pause the match as well in tournaments.

I want a command that shows the bowlers/batters previous over numbers to know what they were doing in the previous overs. The command will be like +prevovers @user and it will show the previous overs of the user in the match. short form for +po

Before the match is start, the embed that is shown on discord which has all the playerlist and everything. It should also show what settings are kept for the match like the tournament name match number if it is a tournament match...also the settings like how much rep limit their max run can they bowl and all these which the users should know before the match starts.
also button on it to basically lock, toss and all can be done from the embed itself as well.

When sub command will be used by captain, it should give a yes no button prompt to confirm that the user is getting subbed. sub can only be used by the captain of the match or the owner of the bot. You cannot sub users which were in the opponent team.
When the match is already going on and the user uses +pl, it should also show scores and all and the match settings and all data along with the match link and everyhting. Basically the +pl command should show all the data of the match and the match link as well.

On the Afk thing, the bot should change the way afk is seen. When a user is afk anytime, it will be counted as afk count and the continuous thing is not there like if continuous afk then only out...if the user basically reaches three afks in their whole batting or bowling anytime, they will be replaced by the next player in the list. the captain can send them anytime again but if they reach 3 afks again in any sequence, they will be given out by afk and then wicket will be given to the opponent team.

The embed that is shown to the user on the dm should also show the match score to them and the match situation.

For the tournament creation, users with admin can only create the tournament, also owner can mark themselves as the organiser and take over the tournament and manage it.

On the stats of any user, i want it to show stats of the user in the tournament as well as friendly matches. So if the user has played 5 friendly matches and 3 tournament matches, it should show the stats of both friendly and tournament matches.....one stat should be overall and should be in tournaments along with their pass matches with all data available...also the tournaments they have played in and their stats in those tournaments.

Add a owner only command to reset the stats of a user in the tournament. This command should be like +resetstats @user and it should reset the stats of the user in the tournament. This command should be only used by the owner of the bot. multiuser mention allowed.

I need buttons as well for tournament management from discord so that the user does not have to type the command everytime...also the fixtures brackets should be shown in the website like a line diagram which shows all the rounds and who is where along with a better points table. basically i want a better tournament interface both on discord and on the website. 

When using the tour table command and fixtures command if we can have a picture then it will look way better.

The site should show all live matches and their scores, also the stats of all players in the tournament and their overall stats in the tournament. The site should also show the upcoming matches and their details. The site should also show the past matches and their details. The site should also show the leaderboard of the tournament and the overall leaderboard of all players in the tournament. The site should also show the rules of the tournament and the rules of the game. The tournamets going on should also be shown.

Add more commands which you think need to added or worked on in the bot. Be in owner ones or match ones i want all types of commands to be added in the bot. Whatever you think is right, just ask about this before doing it

Incorporate these changes and make me a version type md or a file which basically shows all the changes in brief done by you in the codebase and also the new features added by you in the codebase. Also make a file which shows all the commands that are available in the bot and their usage and what they do.

Make sure to document all the changes, features and commands in the docs folder in a proper way so that it is easy to understand for me to use the bot and understand it properly. Each command's usage and what it does should be documented properly in the docs folder. Also make sure to document all the new features added by you in the codebase in a proper way in the docs folder. 