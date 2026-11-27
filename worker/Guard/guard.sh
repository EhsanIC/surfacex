#!/bin/zsh

source ~/.zshrc

guard_sync_programs # take all programs in json file 
guard_enum_all      # to the enumeration for all
guard_ns_all        # run the name server for all programs 
http_all            # run httpx for all programs get nr

# you can use Mr-MSA/watchtower -> for client