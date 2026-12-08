"""FedArtML (MIT, https://github.com/Sapienza-University-Rome/FedArtML, commit d08c0ccae2b008c6f66a62e23431a1b3c6d54c64)"""
import numpy as np


def hellinger_distance(distributions):
    """
    Calculate the Hellinger distance for multiple probability distributions.

        Parameters
        ----------
        distributions : array-like
            Distribution (percentages) of labels for each local node (client).

        Returns
        -------
        hd_val: float
            Hellinger distance.
    """
    n = len(distributions)
    sqrt_d = np.sqrt(distributions)
    h = np.sum((sqrt_d[:, np.newaxis, :] - sqrt_d[np.newaxis, :, :]) ** 2, axis=2)
    hd_val = np.sqrt(np.sum(h) / (2 * n * (n - 1)))
    hd_val = min(hd_val, 1.0)
    return hd_val
