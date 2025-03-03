#!/bin/bash

GIT_DIR=$(git rev-parse --show-toplevel)

for dir in $GIT_DIR/*/;
do
    echo $dir, item count: $(find $dir | wc -l), size: $(du -sh $dir | cut -f1)
done
