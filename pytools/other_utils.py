
def sess_split_with_overlap(sess_cnt, max_sess_size, overlap_sess_size):
    split_idxs = [[i, min(i+max_sess_size, sess_cnt)] for i in range(0, sess_cnt, (max_sess_size - overlap_sess_size))]
    if len(split_idxs) > 1:
        s, e = split_idxs[-1]
        # merge last small batch
        if (e - s) <= max(2 * overlap_sess_size, (max_sess_size - overlap_sess_size)/2):
            split_idxs[-2][1] = e
            split_idxs = split_idxs[:-1]

    p = 0
    spe_idx = []  # (start, overlap_pos, end)
    for s, e in split_idxs:
        if p <= 0:
#            p = (s + e) // 2
            p = s
        spe_idx.append([s, p, e])
        p = e
    return spe_idx
