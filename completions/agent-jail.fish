# fish completion for agent-jail. ./install.sh puts it where fish finds it:
# ~/.config/fish/completions/agent-jail.fish

set -l profiles claude codex agy qwen opencode continue crush copilot chatgpt ollama shell
# Options come before the profile; after it, every word is the agent's.
set -l before "not __fish_seen_subcommand_from $profiles"

complete -c agent-jail -f
complete -c agent-jail -n $before -a claude -d 'Claude Code'
complete -c agent-jail -n $before -a codex -d Codex
complete -c agent-jail -n $before -a agy -d 'Antigravity CLI'
complete -c agent-jail -n $before -a qwen -d 'Qwen Code'
complete -c agent-jail -n $before -a opencode -d OpenCode
complete -c agent-jail -n $before -a continue -d Continue
complete -c agent-jail -n $before -a crush -d Crush
complete -c agent-jail -n $before -a copilot -d 'GitHub Copilot CLI'
complete -c agent-jail -n $before -a chatgpt -d 'ChatGPT desktop app'
complete -c agent-jail -n $before -a ollama -d 'Ollama'
complete -c agent-jail -n $before -a shell -d "bash with the jail's view"

complete -c agent-jail -n $before -l net -x -a 'isolated none host' -d 'Network mode'
complete -c agent-jail -n $before -l allow-host -x -d 'Reach only this host, over HTTPS'
complete -c agent-jail -n $before -l host-port -x -d 'Forward 127.0.0.1:PORT to the host'
complete -c agent-jail -n $before -l jail-port -x -d 'Forward host 127.0.0.1:PORT into the jail'
complete -c agent-jail -n $before -l git -x -a 'protect ro off' -d 'Git protection'
complete -c agent-jail -n $before -l github-auth -d 'Pass GH_TOKEN for GitHub HTTPS Git access in shell or codex'
complete -c agent-jail -n $before -l ro -r -F -d 'Also expose a path read-only'
complete -c agent-jail -n $before -l share-tmp -d "Share the host's /tmp (weakens the jail)"
complete -c agent-jail -n $before -l bin -r -F -d 'Expose an executable read-only on PATH'
complete -c agent-jail -n $before -l hide -x -d 'Also hide project files named like this'
complete -c agent-jail -n $before -l show -x -d "Don't hide files named like this"
complete -c agent-jail -n $before -l no-hide -d 'Hide no files, not even .env and keys'
complete -c agent-jail -n $before -l seccomp -x -a 'on off' -d 'The seccomp filter'
complete -c agent-jail -n $before -l wayland -d 'Expose the Wayland socket (e.g. for clipboard paste)'
complete -c agent-jail -n $before -l no-wayland -d "Don't expose the Wayland socket"
complete -c agent-jail -n $before -l blend -d 'Start Blender inside the jail with MCP on localhost:9876'
complete -c agent-jail -n $before -l agent-context -d "Tell the agent it's in a jail (default)"
complete -c agent-jail -n $before -l no-agent-context -d "Don't tell the agent it's in a jail"
complete -c agent-jail -n $before -l gpu -x -a 'on off' -d 'GPU access (default off, except chatgpt and --blend)'
complete -c agent-jail -n $before -l memory -x -a '25% 50% 75% 4G 8G off' -d 'Memory limit'
complete -c agent-jail -n $before -l tasks -x -a '1024 4096 off' -d 'Process and thread limit'
complete -c agent-jail -n $before -l shell -d "Start bash with the agent's view"
complete -c agent-jail -n $before -l list -d 'List the agents'
complete -c agent-jail -n $before -l check -d 'Check that everything needed is installed'
complete -c agent-jail -n $before -l setup -d 'Ask the first-run questions again'
complete -c agent-jail -n $before -l install -x -a 'claude codex qwen opencode continue crush copilot' \
    -d 'Install or update an agent'
complete -c agent-jail -n $before -l update -d 'Update the installed agents'
complete -c agent-jail -n $before -l install-all -d 'Same as --update'
complete -c agent-jail -n $before -l force -d 'Run in a directory that is normally refused'
complete -c agent-jail -n $before -l dry-run -d 'Print the sandbox command'
complete -c agent-jail -n $before -l print-seccomp -d 'Print the seccomp filter'
complete -c agent-jail -n $before -s h -l help -d 'Show help'
complete -c agent-jail -n $before -l version -d 'Print the version'
